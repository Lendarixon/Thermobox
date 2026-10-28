"""Renders docs/agents_infographic.png (Russian). Usage: python scripts/agent_infographic.py"""
import os
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame

W, H = 1800, 1240
BG = (14, 20, 30)
PANEL = (24, 33, 48)
LINE = (60, 80, 110)
FG = (232, 238, 246)
MUTED = (150, 165, 185)
ACC = (96, 219, 180)
ACC2 = (255, 196, 94)
ACC3 = (132, 170, 255)
RED = (255, 122, 122)

pygame.font.init()
for name in ("segoeui", "arial", "calibri"):
    if pygame.font.match_font(name):
        FONT = name
        break
else:
    FONT = None


def font(size, bold=False):
    return pygame.font.SysFont(FONT, size, bold=bold)


F_T, F_H, F_B, F_S = font(54, True), font(30, True), font(22), font(19)
surf = pygame.Surface((W, H))
surf.fill(BG)


def wrap(text, f, width):
    out, line = [], ""
    for word in text.split(" "):
        t = (line + " " + word).strip()
        if f.size(t)[0] <= width:
            line = t
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    return out


def panel(x, y, w, h, title, color):
    pygame.draw.rect(surf, PANEL, (x, y, w, h), border_radius=14)
    pygame.draw.rect(surf, color, (x, y, 8, h), border_radius=4)
    surf.blit(F_H.render(title, True, color), (x + 24, y + 14))
    return y + 62


def bullets(x, y, w, items, f=F_B, color=FG, gap=8):
    for it in items:
        lines = wrap(it, f, w - 28)
        pygame.draw.circle(surf, ACC, (x + 6, y + f.get_height() // 2 + 1), 4)
        for ln in lines:
            surf.blit(f.render(ln, True, color), (x + 24, y))
            y += f.get_height() + 3
        y += gap
    return y


surf.blit(F_T.render("Агенты Thermobox", True, ACC), (50, 30))
surf.blit(F_B.render("Что это, из чего состоят и как принимают решения. Мир без банков и государства: всё возникает из химии, энергии и убеждений.",
                     True, MUTED), (50, 98))

# --- panel 1: what is an agent
x0, y0 = 40, 150
y = panel(x0, y0, 560, 510, "1. Что такое агент", ACC)
y = bullets(x0 + 20, y, 520, [
    "Не объект с кодом, а строка в массивах (структура массивов, numpy/numba): так считаются десятки тысяч агентов.",
    "Игрок — такая же запись, как остальные. Отличие одно: решения за него принимаешь ты (или твои правила «если-то»).",
    "Живёт на клетках карты, голодает, торгует, грабит, размножается и умирает. Новые поколения заметны по ходу игры.",
    "Выбирает действия по убеждениям, а не по истине: его знания могут быть неполными, устаревшими или ложными.",
])

# --- panel 2: what it has
x1 = 620
y = panel(x1, y0, 1140, 510, "2. Что у агента есть", ACC2)
cols = [
    ("Тело", ["Энергия (свободная эксергия): без притока — смерть",
              "Здоровье: токсины его снижают",
              "Возраст, мягкая смертность от старости",
              "Позиция, связь с родителем, счётчик убийств"]),
    ("Геном: 16 генов × 8 бит", ["усвоение, радиус восприятия, ёмкость памяти, скорость обучения",
                                  "временнóе предпочтение, риск, доверие, агрессия",
                                  "сила, плодовитость, метаболизм, скорость",
                                  "стойкость к токсинам, грузоподъёмность, общительность, долголетие",
                                  "Каждый ген стоит энергии (выпуклая цена): «всё на максимум» невыгодно"]),
    ("Вещи и знания", ["Инвентарь: 8 слотов (соединение, количество, возраст — всё портится)",
                       "Память: 32 слота в 4-way кэше (что, о чём, значение, уверенность, время, от кого, сколько пересказов)",
                       "Уверенность затухает со временем (считается лениво при чтении)",
                       "Малая линейная модель свойств веществ, учится по «сюрпризу»"]),
]
cw = 360
for i, (t, items) in enumerate(cols):
    cx = x1 + 24 + i * (cw + 14)
    surf.blit(F_B.render(t, True, ACC2), (cx, y))
    bullets(cx, y + 34, cw - 10, items, f=F_S, gap=6)

# --- panel 3: how it decides (flow)
y3 = 680
y = panel(40, y3, 1720, 250, "3. Как агент принимает решение (каждый тик решает только 1/N агентов)", ACC3)
steps = [
    ("Смотрит", "клетки в радиусе восприятия, соседей, свои вещи"),
    ("Вспоминает", "слоты памяти и свою модель свойств: что где и сколько стоит"),
    ("Оценивает", "полезность действий на 1–2 шага вперёд по убеждениям + шум"),
    ("Действует", "добыть, переработать, торговать, изъять силой, идти, отдыхать"),
    ("Учится", "сюрприз = ошибка прогноза → правит память и доверие"),
]
bw, gap = 316, 20
for i, (t, d) in enumerate(steps):
    bx = 64 + i * (bw + gap)
    pygame.draw.rect(surf, (34, 46, 68), (bx, y + 4, bw, 138), border_radius=12)
    surf.blit(F_B.render(t, True, ACC3), (bx + 14, y + 14))
    for j, ln in enumerate(wrap(d, F_S, bw - 28)):
        surf.blit(F_S.render(ln, True, FG), (bx + 14, y + 52 + j * 25))
    if i < len(steps) - 1:
        pygame.draw.polygon(surf, ACC3, [(bx + bw + 3, y + 62), (bx + bw + 19, y + 73), (bx + bw + 3, y + 84)])

# --- panel 4: actions & life
y4 = 950
y = panel(40, y4, 850, 260, "4. Действия", ACC)
bullets(60, y, 810, [
    "Добыча и переработка: химия как переписывание графов, реакции при ΔG<0 или с притоком энергии, катализ",
    "Торговля: локальный бартер в клетке, глобальной цены и денег нет — смотрим, не появится ли «самое ходовое» благо",
    "Изъятие силой: стоит энергии, исход по силе и защите предметов; у защитника преимущество",
    "Рассказать / перенять: обмен слотами памяти с дисконтом по доверию; ложь возможна",
], f=F_S, gap=4)

y = panel(910, y4, 850, 260, "5. Жизнь и смерть", RED)
bullets(930, y, 810, [
    "Метаболизм каждый тик; голод, токсины, насилие и старость убивают",
    "Размножение при избытке энергии: кроссовер + мутации, ~30% знаний родителя передаётся",
    "Наблюдаем: династии, грабители и жертвы, самые долгие жизни, вымирание и рост популяции",
    "Скорость: ~20 000 агентов при 5 тиках/с на CPU; порт на GPU готовится",
], f=F_S, gap=4)

surf.blit(F_S.render("Thermobox — симулятор экономики без заранее заданных денег и институтов. Данные из реальных прогонов (сиды 1–11), статус слоёв и ограничения: MORNING_REPORT.md",
                     True, MUTED), (40, H - 28))
os.makedirs("docs", exist_ok=True)
pygame.image.save(surf, "docs/agents_infographic.png")
print("wrote docs/agents_infographic.png", pygame.font.match_font(FONT) if FONT else "default font")
