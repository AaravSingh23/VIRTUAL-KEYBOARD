import cv2
import mediapipe as mp
from mediapipe.python.solutions import hands as mp_solutions_hands
from mediapipe.python.solutions import drawing_utils as mp_draw_utils
import math
import numpy as np
from pynput.keyboard import Controller as KbController, Key
from pynput.mouse import Controller as MouseController, Button as MouseBtn

CAM_INDEX = 0
CAM_W, CAM_H = 1280, 720
WIN_W, WIN_H = 1600, 900
SCREEN_W, SCREEN_H = 1280, 832

FRAME_MARGIN = 100
SMOOTHING = 5

PINCH_DIST = 40
PINCH_CONFIRM_FRAMES = 5
CLICK_COOLDOWN = 20

KEYS = [
    ["1","2","3","4","5","6","7","8","9","0"],
    ["Q","W","E","R","T","Y","U","I","O","P"],
    ["A","S","D","F","G","H","J","K","L",";"],
    ["Z","X","C","V","B","N","M",",",".","/"],
]

KEY_SIZE = 50
KEY_GAP = 10
KEY_X0 = 650
KEY_Y0 = 80

CLR_WHITE  = (255, 255, 255)
CLR_GREEN  = (0, 255, 0)
CLR_ORANGE = (0, 200, 255)
CLR_RED    = (0, 0, 255)
CLR_BLUE   = (255, 100, 0)
CLR_PINK   = (120, 50, 255)
CLR_YELLOW = (0, 210, 255)
CLR_CYAN   = (255, 220, 0)


class Button:
    def __init__(self, pos, label, size=(KEY_SIZE, KEY_SIZE)):
        self.pos = list(pos)
        self.label = label
        self.size = list(size)

    @property
    def x(self): return self.pos[0]
    @property
    def y(self): return self.pos[1]
    @property
    def w(self): return self.size[0]
    @property
    def h(self): return self.size[1]

    def contains(self, px, py):
        return self.x < px < self.x + self.w and self.y < py < self.y + self.h


def build_button_list():
    buttons = []
    step = KEY_SIZE + KEY_GAP

    for row_idx, row_keys in enumerate(KEYS):
        for col_idx, label in enumerate(row_keys):
            bx = KEY_X0 + col_idx * step
            by = KEY_Y0 + row_idx * step
            buttons.append(Button([bx, by], label))

    bot_y = KEY_Y0 + 4 * step
    total_w = 10 * step - KEY_GAP

    caps_w = 2 * step - KEY_GAP
    enter_w = 3 * step - KEY_GAP
    space_w = total_w - caps_w - enter_w - 2 * KEY_GAP

    caps_x = KEY_X0
    space_x = caps_x + caps_w + KEY_GAP
    enter_x = space_x + space_w + KEY_GAP

    buttons.append(Button([caps_x, bot_y], "CAPS", size=(caps_w, KEY_SIZE)))
    buttons.append(Button([space_x, bot_y], "Space", size=(space_w, KEY_SIZE)))
    buttons.append(Button([enter_x, bot_y], "ENTER", size=(enter_w, KEY_SIZE)))

    act_y = KEY_Y0 + 5 * step
    act_w = (total_w - 2 * KEY_GAP) // 3

    bksp_x = KEY_X0
    wrd_x = KEY_X0 + act_w + KEY_GAP
    clr_x = KEY_X0 + 2 * (act_w + KEY_GAP)

    buttons.append(Button([bksp_x, act_y], "⌫", size=(act_w, KEY_SIZE)))
    buttons.append(Button([wrd_x, act_y], "⌫WRD", size=(act_w, KEY_SIZE)))
    buttons.append(Button([clr_x, act_y], "CLR", size=(act_w, KEY_SIZE)))

    return buttons


def draw_keyboard_bg(img, x, y, w, h):
    pass


def _tint(img, x, y, w, h, color, alpha):
    x, y, w, h = int(x), int(y), int(w), int(h)
    if x + w > img.shape[1] or y + h > img.shape[0] or x < 0 or y < 0:
        return
    region = img[y:y+h, x:x+w]
    color_rect = np.full(region.shape, color, dtype=np.uint8)
    img[y:y+h, x:x+w] = cv2.addWeighted(region, 1 - alpha, color_rect, alpha, 0)


def draw_button(img, btn, hovered=False, pressed=False, caps_on=False):
    bx, by, bw, bh = btn.x, btn.y, btn.w, btn.h
    lbl = btn.label

    is_destructive = lbl in ("⌫WRD", "CLR")
    is_caps = lbl == "CAPS"
    is_enter = lbl == "ENTER"

    if is_destructive:
        idle_border = CLR_PINK
    elif is_caps and caps_on:
        idle_border = CLR_YELLOW
    elif is_enter:
        idle_border = CLR_CYAN
    else:
        idle_border = CLR_WHITE

    if pressed:
        tint_clr = CLR_RED if is_destructive else CLR_GREEN
        tint_alpha = 0.55 if is_destructive else 0.50
    elif hovered:
        tint_clr = CLR_PINK if is_destructive else CLR_WHITE
        tint_alpha = 0.30 if is_destructive else 0.22
    elif is_caps and caps_on:
        tint_clr, tint_alpha = CLR_YELLOW, 0.20
    else:
        tint_clr, tint_alpha = None, 0.0

    if tint_alpha > 0:
        _tint(img, bx, by, bw, bh, tint_clr, tint_alpha)
        cv2.rectangle(img, (bx, by), (bx+bw, by+bh), idle_border, 2)
    else:
        cv2.rectangle(img, (bx, by), (bx+bw, by+bh), idle_border, 1)

    lbl_clr = (CLR_PINK if is_destructive else
               CLR_YELLOW if is_caps else
               CLR_CYAN if is_enter else
               CLR_WHITE)

    shadow = (50, 50, 50)

    def txt(text, x, y, scale=2.0, clr=CLR_WHITE, thickness=2):
        cv2.putText(img, text, (x+2, y+2), cv2.FONT_HERSHEY_PLAIN, scale, shadow, thickness)
        cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_PLAIN, scale, clr, thickness)

    if lbl == "Space":
        txt("Space", bx + bw//2 - 38, by + 34)
    elif lbl == "CAPS":
        indicator = "ON " if caps_on else "OFF"
        txt("CAPS", bx + 8, by + 22, scale=1.5, clr=lbl_clr)
        txt(indicator, bx + 14, by + 42, scale=1.5,
            clr=CLR_YELLOW if caps_on else (150, 150, 150))
    elif lbl == "ENTER":
        txt("ENTER", bx + bw//2 - 44, by + 34, scale=1.8, clr=lbl_clr)
    elif lbl == "⌫":
        txt("BKSP", bx + 6, by + 34, scale=1.6, clr=CLR_WHITE)
    elif lbl == "⌫WRD":
        txt("<WRD", bx + 4, by + 22, scale=1.4, clr=lbl_clr)
        txt("DEL", bx + 14, by + 42, scale=1.4, clr=lbl_clr)
    elif lbl == "CLR":
        txt("CLR", bx + 14, by + 34, scale=2.0, clr=lbl_clr)
    else:
        txt(lbl, bx + 14, by + 36)


def draw_hud(img, typed_text, fps, caps_on):
    cv2.rectangle(img, (0, 0), (CAM_W, 55), (15, 15, 15), -1)

    fps_clr = CLR_GREEN if fps >= 20 else CLR_ORANGE
    cv2.putText(img, f"FPS:{fps:.0f}", (8, 38),
                cv2.FONT_HERSHEY_PLAIN, 2, fps_clr, 2)

    if caps_on:
        cv2.putText(img, "CAPS", (100, 38),
                    cv2.FONT_HERSHEY_PLAIN, 2, CLR_YELLOW, 2)

    display = typed_text[-44:] if len(typed_text) > 44 else typed_text
    tx_x = 160 if caps_on else 110
    cv2.putText(img, display, (tx_x, 38),
                cv2.FONT_HERSHEY_PLAIN, 2, CLR_WHITE, 2)

    cv2.putText(img,
        "L=mouse  R=keyboard  Pinch=act  CAPS=shift  <WRD=del word  CLR=clear  Q=quit",
        (8, CAM_H - 8), cv2.FONT_HERSHEY_PLAIN, 1.1, (160, 160, 160), 1)


def pinch_info(lms, frame_w, frame_h):
    idx = lms.landmark[8]
    thm = lms.landmark[4]
    ix, iy = int(idx.x * frame_w), int(idx.y * frame_h)
    tx, ty = int(thm.x * frame_w), int(thm.y * frame_h)
    return math.hypot(tx - ix, ty - iy), (ix, iy), (tx, ty)


def main():
    cap = cv2.VideoCapture(CAM_INDEX)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_H)

    cv2.namedWindow("Virtual Keyboard", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Virtual Keyboard", WIN_W, WIN_H)

    mp_hands = mp_solutions_hands
    hands = mp_hands.Hands(min_detection_confidence=0.8,
                           min_tracking_confidence=0.7,
                           max_num_hands=2)
    mp_draw = mp_draw_utils
    spec_lm = mp_draw.DrawingSpec(color=(0, 255, 200), thickness=1, circle_radius=3)
    spec_conn = mp_draw.DrawingSpec(color=(160, 160, 160), thickness=1)

    kb = KbController()
    os_mouse = MouseController()
    buttons = build_button_list()

    step = KEY_SIZE + KEY_GAP
    kb_pad = 18
    kb_bg_x = KEY_X0 - kb_pad
    kb_bg_y = KEY_Y0 - kb_pad
    kb_bg_w = 10 * step - KEY_GAP + 2 * kb_pad
    kb_bg_h = 6 * step - KEY_GAP + 2 * kb_pad

    ploc_x, ploc_y = 0, 0
    pinch_frames = 0
    mouse_cooldown = 0
    kb_clicked = False
    kb_delay = 0
    typed_text = ""
    caps_on = False

    prev_tick = cv2.getTickCount()

    while True:
        ok, frame = cap.read()
        if not ok:
            print("Cannot read from camera, check CAM_INDEX.")
            break

        frame = cv2.flip(frame, 1)
        fh, fw = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = hands.process(rgb)

        hovered_btn = None
        kb_is_pinching = False

        if res.multi_hand_landmarks and res.multi_handedness:
            for lms, handedness in zip(res.multi_hand_landmarks, res.multi_handedness):
                label = handedness.classification[0].label
                mp_draw.draw_landmarks(frame, lms,
                                       mp_hands.HAND_CONNECTIONS,
                                       spec_lm, spec_conn)

                dist, (ix, iy), (tx, ty) = pinch_info(lms, fw, fh)
                is_pinched = dist < PINCH_DIST

                if label == "Right":
                    for btn in buttons:
                        if btn.contains(ix, iy):
                            hovered_btn = btn
                            break

                    dot_clr = CLR_GREEN if is_pinched else CLR_WHITE
                    if is_pinched:
                        kb_is_pinching = True
                    cv2.circle(frame, (ix, iy), 8, dot_clr, cv2.FILLED)
                    cv2.circle(frame, (tx, ty), 8, dot_clr, cv2.FILLED)
                    cv2.line(frame, (ix, iy), (tx, ty), dot_clr, 2)

                elif label == "Left":
                    sx = np.interp(ix, (FRAME_MARGIN, fw - FRAME_MARGIN), (0, SCREEN_W))
                    sy = np.interp(iy, (FRAME_MARGIN, fh - FRAME_MARGIN), (0, SCREEN_H))
                    a = 1.0 / SMOOTHING
                    cloc_x = ploc_x + (sx - ploc_x) * a
                    cloc_y = ploc_y + (sy - ploc_y) * a
                    os_mouse.position = (cloc_x, cloc_y)
                    ploc_x, ploc_y = cloc_x, cloc_y

                    if mouse_cooldown > 0:
                        mouse_cooldown -= 1

                    if is_pinched:
                        pinch_frames += 1
                        dot_clr = CLR_BLUE
                        if pinch_frames == PINCH_CONFIRM_FRAMES and mouse_cooldown == 0:
                            os_mouse.click(MouseBtn.left, 1)
                            mouse_cooldown = CLICK_COOLDOWN
                            dot_clr = CLR_RED
                    else:
                        pinch_frames = 0
                        dot_clr = CLR_ORANGE

                    cv2.circle(frame, (ix, iy), 10, dot_clr, cv2.FILLED)
                    cv2.circle(frame, (tx, ty), 10, dot_clr, cv2.FILLED)
                    cv2.line(frame, (ix, iy), (tx, ty), dot_clr, 3)

        draw_keyboard_bg(frame, kb_bg_x, kb_bg_y, kb_bg_w, kb_bg_h)

        for btn in buttons:
            is_hov = btn == hovered_btn
            is_prs = is_hov and kb_is_pinching
            draw_button(frame, btn, hovered=is_hov, pressed=is_prs, caps_on=caps_on)

            if is_prs and not kb_clicked:
                lbl = btn.label

                if lbl == "Space":
                    kb.press(Key.space)
                    kb.release(Key.space)
                    typed_text += " "

                elif lbl == "ENTER":
                    kb.press(Key.enter)
                    kb.release(Key.enter)
                    typed_text += "↵"

                elif lbl == "CAPS":
                    caps_on = not caps_on

                elif lbl == "⌫":
                    kb.press(Key.backspace)
                    kb.release(Key.backspace)
                    typed_text = typed_text[:-1]

                elif lbl == "⌫WRD":
                    stripped = typed_text.rstrip()
                    last_space = stripped.rfind(" ")
                    if stripped:
                        n_del = len(stripped) if last_space == -1 else len(typed_text) - last_space - 1
                        for _ in range(n_del):
                            kb.press(Key.backspace)
                            kb.release(Key.backspace)
                        typed_text = "" if last_space == -1 else typed_text[:last_space + 1]

                elif lbl == "CLR":
                    for _ in range(len(typed_text)):
                        kb.press(Key.backspace)
                        kb.release(Key.backspace)
                    typed_text = ""

                else:
                    char = lbl.upper() if caps_on else lbl.lower()
                    kb.press(char)
                    kb.release(char)
                    typed_text += lbl.upper() if caps_on else lbl

                kb_clicked = True
                kb_delay = 0

        if kb_clicked:
            kb_delay += 1
            if kb_delay > 15:
                kb_clicked = False

        now = cv2.getTickCount()
        fps = cv2.getTickFrequency() / (now - prev_tick)
        prev_tick = now
        draw_hud(frame, typed_text, fps, caps_on)

        cv2.imshow("Virtual Keyboard", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()