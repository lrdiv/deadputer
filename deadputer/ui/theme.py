import pygame

SIZE = (320, 170)  # logical resolution: the CardputerZero's 1.9" 320x170 LCD
BG = (14, 14, 18)
FG = (230, 230, 235)
DIM = (130, 130, 148)
ACCENT = (232, 178, 60)
SEL_BG = (64, 28, 36)
BAR_BG = (40, 40, 52)
BAR = (200, 50, 60)
ERR = (255, 120, 110)
HEADER_H, FOOTER_H, ROW_H = 20, 14, 22


class Fonts:
    def __init__(self):
        self.body = pygame.font.Font(None, 26)
        self.small = pygame.font.Font(None, 18)


def ellipsize(font, text: str, width: int) -> str:
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


def fmt_time(sec: float) -> str:
    sec = int(max(0, sec))
    return f"{sec // 60}:{sec % 60:02d}"
