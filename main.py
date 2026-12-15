import json
import math
import os
import random
import sys
import threading
import time

import pygame

# ---------------------------------------------------------------
#  ШАХМАТЫ для Pydroid 3 (Pygame), версия 8.1
#  - главное меню: ник (с эло), «Играть», «Настройки» (громкость, язык)
#  - «Играть»: игра с ботами (5 уровней), игра вживую, рейтинговая игра
#  - рейтинговая игра: случайный цвет, без отмены хода, бот подбирается по эло,
#    победа +100, поражение -100 (эло не бывает ниже 0)
#  - звуки, список ходов, сохранение партии, ничьи (пат, повтор, 50 ходов, мало фигур)
#  Профиль хранится в chess_profile.json, партия в chess_save.json (рядом со скриптом).
#  - разбор партии после её конца: значки !! ! ?! ? ?? на фигуре, оценка, лучший ход
#  - после пата оба короля подсвечиваются нежно-голубым
#  - заставка и экран загрузки, плавные переходы между экранами
#  - тихий звук и «вдавливание» кнопок
#  - косметика: доски, фигуры, фон (космос, пустыня) и где показывать фон
#  7.1: бот-гроссмейстер (6 звёзд), оценки разбора «Отличный ход» (звезда) и «книжка»,
#       подсказка лучшего хода значками, аватары-флаги и профиль, ник до 15 символов,
#       новые доски (деревянная, морская) и фоны (белый градиент, «стикеры»)
#  7.2: новые аватары (фигуры пополам, значки оценок), деревянные фигуры,
#       что съедено (как на chess.com), плавное движение фигур,
#       «Игра со звёздами» (Карлсен, Накамура, Гукеш: темп и стиль, без эло)
#  8:   игра с тренером (пешка-подсказчик, отмена хода), блиц и рапид с часами (на рейтинг),
#       эффекты взятия, испытания с наградами, запрос имени при первом запуске
#  8.1: «Новогоднее испытание» (Подарок, Ёлка, Дед Мороз): новогодняя аватарка, фон и эффект
#       «конфеты и подарки»; новогодний экран загрузки; метки ходов (как в разборе) в игре с тренером
# ---------------------------------------------------------------

CHECK_FLASH = 2.0       # сколько секунд краснеет король при шахе (с затуханием)
NICK_MAX = 15           # максимальная длина ника
ELO_STEP = 100          # сколько эло за победу / поражение
INTRO_ENABLED = True    # заставка и экран загрузки при запуске
LOADING_SECONDS = 21.0  # сколько длится «загрузка» (20-22 секунды)
ALLOW_SKIP = False      # True - заставку и загрузку можно пропустить касанием

FILES = "abcdefgh"
START = [
    "rnbqkbnr",
    "pppppppp",
    "........",
    "........",
    "........",
    "........",
    "PPPPPPPP",
    "RNBQKBNR",
]

N_OFF = [(1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)]
K_OFF = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
ROOK = [(1, 0), (-1, 0), (0, 1), (0, -1)]
BISH = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
CORNERS = {(7, 0): "wQ", (7, 7): "wK", (0, 0): "bQ", (0, 7): "bK"}


def new_board():
    board = []
    for row in START:
        line = []
        for ch in row:
            if ch == ".":
                line.append(None)
            else:
                line.append(("b" if ch.islower() else "w") + ch.upper())
        board.append(line)
    return board


def inside(r, c):
    return 0 <= r < 8 and 0 <= c < 8


def opp(color):
    return "b" if color == "w" else "w"


def attacked(board, r, c, by):
    """Бьёт ли сторона `by` клетку (r, c)."""
    d = 1 if by == "w" else -1
    for dc in (-1, 1):
        rr, cc = r + d, c + dc
        if inside(rr, cc) and board[rr][cc] == by + "P":
            return True
    for dr, dc in N_OFF:
        rr, cc = r + dr, c + dc
        if inside(rr, cc) and board[rr][cc] == by + "N":
            return True
    for dr, dc in K_OFF:
        rr, cc = r + dr, c + dc
        if inside(rr, cc) and board[rr][cc] == by + "K":
            return True
    for dirs, types in ((ROOK, "RQ"), (BISH, "BQ")):
        for dr, dc in dirs:
            rr, cc = r + dr, c + dc
            while inside(rr, cc):
                p = board[rr][cc]
                if p:
                    if p[0] == by and p[1] in types:
                        return True
                    break
                rr += dr
                cc += dc
    return False


def find_king(board, color):
    for r in range(8):
        for c in range(8):
            if board[r][c] == color + "K":
                return r, c
    return None


def in_check(board, color):
    kr, kc = find_king(board, color)
    return attacked(board, kr, kc, opp(color))


def apply_move(board, ep, r, c, r2, c2):
    """Делает ход на доске (включая взятие на проходе и рокировку)."""
    p = board[r][c]
    if p[1] == "P" and (r2, c2) == ep and c != c2 and board[r2][c2] is None:
        board[r][c2] = None
    if p[1] == "K" and abs(c2 - c) == 2:
        if c2 == 6:
            board[r][5] = board[r][7]
            board[r][7] = None
        else:
            board[r][3] = board[r][0]
            board[r][0] = None
    board[r2][c2] = p
    board[r][c] = None


class Game:
    def __init__(self):
        self.reset()

    def reset(self):
        self.board = new_board()
        self.turn = "w"
        self.castle = {"wK": True, "wQ": True, "bK": True, "bQ": True}
        self.ep = None
        self.last = None
        self.promo = None
        self.history = []
        self.log = []              # [r, c, r2, c2, превращение, запись хода]
        self.pending_san = ""
        self.pending_event = "move"
        self.sound_queue = []
        self.halfmove = 0          # счётчик для правила 50 ходов (в полуходах)
        self.pos_counts = {self.pos_key(): 1}
        self.refresh()

    # ---------- генерация ходов ----------
    def pseudo(self, r, c):
        b = self.board
        p = b[r][c]
        col, t = p[0], p[1]
        enemy = opp(col)
        res = []
        if t == "P":
            d = -1 if col == "w" else 1
            start = 6 if col == "w" else 1
            if inside(r + d, c) and not b[r + d][c]:
                res.append((r + d, c))
                if r == start and not b[r + 2 * d][c]:
                    res.append((r + 2 * d, c))
            for dc in (-1, 1):
                rr, cc = r + d, c + dc
                if inside(rr, cc):
                    if b[rr][cc] and b[rr][cc][0] == enemy:
                        res.append((rr, cc))
                    elif self.ep == (rr, cc):
                        res.append((rr, cc))
        elif t in "NK":
            for dr, dc in (N_OFF if t == "N" else K_OFF):
                rr, cc = r + dr, c + dc
                if inside(rr, cc) and (not b[rr][cc] or b[rr][cc][0] == enemy):
                    res.append((rr, cc))
            if t == "K":
                home = 7 if col == "w" else 0
                if (r, c) == (home, 4) and not attacked(b, home, 4, enemy):
                    if (self.castle[col + "K"] and b[home][7] == col + "R"
                            and not b[home][5] and not b[home][6]
                            and not attacked(b, home, 5, enemy)
                            and not attacked(b, home, 6, enemy)):
                        res.append((home, 6))
                    if (self.castle[col + "Q"] and b[home][0] == col + "R"
                            and not b[home][1] and not b[home][2] and not b[home][3]
                            and not attacked(b, home, 3, enemy)
                            and not attacked(b, home, 2, enemy)):
                        res.append((home, 2))
        else:
            if t == "R":
                dirs = ROOK
            elif t == "B":
                dirs = BISH
            else:
                dirs = ROOK + BISH
            for dr, dc in dirs:
                rr, cc = r + dr, c + dc
                while inside(rr, cc):
                    q = b[rr][cc]
                    if q is None:
                        res.append((rr, cc))
                    else:
                        if q[0] == enemy:
                            res.append((rr, cc))
                        break
                    rr += dr
                    cc += dc
        return res

    def legal(self, r, c):
        col = self.board[r][c][0]
        out = []
        for r2, c2 in self.pseudo(r, c):
            nb = [row[:] for row in self.board]
            apply_move(nb, self.ep, r, c, r2, c2)
            if not in_check(nb, col):
                out.append((r2, c2))
        return out

    # ---------- запись хода ----------
    def san_prefix(self, r, c, r2, c2):
        """Запись хода (без + / # и превращения). Вызывать ДО выполнения хода."""
        b = self.board
        p = b[r][c]
        t = p[1]
        capture = b[r2][c2] is not None or (t == "P" and c != c2)
        if t == "K" and abs(c2 - c) == 2:
            return "O-O" if c2 == 6 else "O-O-O"
        s = ""
        if t != "P":
            s += t
            others = []
            for rr in range(8):
                for cc in range(8):
                    if b[rr][cc] == p and (rr, cc) != (r, c):
                        if (r2, c2) in self.legal(rr, cc):
                            others.append((rr, cc))
            if others:
                if all(cc != c for rr, cc in others):
                    s += FILES[c]
                elif all(rr != r for rr, cc in others):
                    s += str(8 - r)
                else:
                    s += FILES[c] + str(8 - r)
        elif capture:
            s += FILES[c]
        if capture:
            s += "x"
        s += FILES[c2] + str(8 - r2)
        return s

    # ---------- состояние ----------
    def pos_key(self):
        return (tuple(tuple(row) for row in self.board), self.turn,
                tuple(sorted(self.castle.items())), self.ep)

    def _any_legal(self):
        for r in range(8):
            for c in range(8):
                p = self.board[r][c]
                if p and p[0] == self.turn and self.legal(r, c):
                    return True
        return False

    def _draw_reason(self):
        if self.pos_counts.get(self.pos_key(), 0) >= 3:
            return "repetition"
        if self.halfmove >= 100:
            return "fifty"
        pieces = [p for row in self.board for p in row if p and p[1] != "K"]
        if not pieces or (len(pieces) == 1 and pieces[0][1] in "BN"):
            return "material"
        return None

    def refresh(self):
        self.check = in_check(self.board, self.turn)
        # когда начался шах (для плавного затухания подсветки)
        self.check_started = time.time() if self.check else None
        self.has_moves = self._any_legal()
        self.draw_reason = self._draw_reason() if self.has_moves else None

    @property
    def over(self):
        return (not self.has_moves) or self.draw_reason is not None

    @property
    def mate(self):
        return (not self.has_moves) and self.check

    def snapshot(self):
        return ([row[:] for row in self.board], self.turn,
                dict(self.castle), self.ep, self.last, len(self.log),
                self.halfmove, dict(self.pos_counts))

    def undo(self):
        if self.history and not self.promo:
            (self.board, self.turn, self.castle, self.ep, self.last, n,
             self.halfmove, self.pos_counts) = self.history.pop()
            del self.log[n:]
            self.sound_queue = []
            self.refresh()

    def move(self, r, c, r2, c2):
        self.history.append(self.snapshot())
        col, t = self.board[r][c]
        capture = self.board[r2][c2] is not None or (t == "P" and c != c2)
        self.pending_san = self.san_prefix(r, c, r2, c2)
        self.pending_event = "capture" if capture else "move"
        self.log.append([r, c, r2, c2, "", None])
        self.halfmove = 0 if (t == "P" or capture) else self.halfmove + 1
        if t == "K":
            self.castle[col + "K"] = False
            self.castle[col + "Q"] = False
        for sq in ((r, c), (r2, c2)):
            if sq in CORNERS:
                self.castle[CORNERS[sq]] = False
        apply_move(self.board, self.ep, r, c, r2, c2)
        self.ep = ((r + r2) // 2, c) if t == "P" and abs(r2 - r) == 2 else None
        self.last = ((r, c), (r2, c2))
        if t == "P" and r2 in (0, 7):
            self.promo = (r2, c2)
        else:
            self.end_turn()

    def choose_promo(self, t):
        r, c = self.promo
        self.board[r][c] = self.turn + t
        self.promo = None
        self.log[-1][4] = t
        self.pending_san += "=" + t
        self.end_turn()

    def end_turn(self):
        self.turn = opp(self.turn)
        k = self.pos_key()
        self.pos_counts[k] = self.pos_counts.get(k, 0) + 1
        self.refresh()
        if self.mate:
            suffix, ev = "#", "mate"
        elif self.over:
            suffix, ev = "", "stalemate"
        elif self.check:
            suffix, ev = "+", "check"
        else:
            suffix, ev = "", self.pending_event
        self.log[-1][5] = self.pending_san + suffix
        self.sound_queue.append(ev)


# ===================== БОТ =====================
VAL = {"P": 100, "N": 320, "B": 330, "R": 500, "Q": 900, "K": 0}
MATE = 100000
INF = 10 ** 9


def _build_tables():
    pst = {t: [[0] * 8 for _ in range(8)] for t in "PNBRQ"}
    kmid = [[0] * 8 for _ in range(8)]
    kend = [[0] * 8 for _ in range(8)]
    for r in range(8):
        for c in range(8):
            cen = (7 - max(abs(2 * r - 7), abs(2 * c - 7))) // 2   # 0..3
            pst["N"][r][c] = cen * 10
            pst["B"][r][c] = cen * 5
            pst["Q"][r][c] = cen * 2
            pst["R"][r][c] = 10 if r == 1 else 0
            if 1 <= r <= 6:
                adv = 6 - r
                pst["P"][r][c] = adv * 6 + (adv * 2 if c in (3, 4) else 0)
            kmid[r][c] = -15 * (7 - r) + (12 if r == 7 and c in (1, 2, 6) else 0)
            kend[r][c] = cen * 10
    return pst, kmid, kend


PST, KMID, KEND = _build_tables()


def evaluate(board, color, style=None):
    s = 0
    mat = 0
    wk = bk = None
    for r in range(8):
        row = board[r]
        for c in range(8):
            p = row[c]
            if p is None:
                continue
            t = p[1]
            if t == "K":
                if p[0] == "w":
                    wk = (r, c)
                else:
                    bk = (r, c)
                continue
            if p[0] == "w":
                s += VAL[t] + PST[t][r][c]
            else:
                s -= VAL[t] + PST[t][7 - r][c]
            if t != "P":
                mat += VAL[t]
    table = KEND if mat < 1400 else KMID
    if wk:
        s += table[wk[0]][wk[1]]
    if bk:
        s -= table[7 - bk[0]][bk[1]]
    if style:
        s += style_bonus(board, style)
    return s if color == "w" else -s


def gen(board, color, caps=False):
    """Быстрая генерация псевдо-легальных ходов для поиска (без рокировки и взятия на проходе)."""
    moves = []
    for r in range(8):
        row = board[r]
        for c in range(8):
            p = row[c]
            if p is None or p[0] != color:
                continue
            t = p[1]
            if t == "P":
                d = -1 if color == "w" else 1
                r1 = r + d
                if 0 <= r1 < 8:
                    if not caps and board[r1][c] is None:
                        moves.append((r, c, r1, c))
                        if r == (6 if color == "w" else 1) and board[r1 + d][c] is None:
                            moves.append((r, c, r1 + d, c))
                    for dc in (-1, 1):
                        cc = c + dc
                        if 0 <= cc < 8:
                            q = board[r1][cc]
                            if q is not None and q[0] != color:
                                moves.append((r, c, r1, cc))
            elif t == "N" or t == "K":
                for dr, dc in (N_OFF if t == "N" else K_OFF):
                    rr = r + dr
                    cc = c + dc
                    if 0 <= rr < 8 and 0 <= cc < 8:
                        q = board[rr][cc]
                        if q is None:
                            if not caps:
                                moves.append((r, c, rr, cc))
                        elif q[0] != color:
                            moves.append((r, c, rr, cc))
            else:
                if t == "R":
                    dirs = ROOK
                elif t == "B":
                    dirs = BISH
                else:
                    dirs = ROOK + BISH
                for dr, dc in dirs:
                    rr = r + dr
                    cc = c + dc
                    while 0 <= rr < 8 and 0 <= cc < 8:
                        q = board[rr][cc]
                        if q is None:
                            if not caps:
                                moves.append((r, c, rr, cc))
                        else:
                            if q[0] != color:
                                moves.append((r, c, rr, cc))
                            break
                        rr += dr
                        cc += dc
    return moves


def make(board, kings, m):
    r, c, r2, c2 = m
    p = board[r][c]
    cap = board[r2][c2]
    board[r][c] = None
    if p[1] == "P" and (r2 == 0 or r2 == 7):
        board[r2][c2] = p[0] + "Q"
    else:
        board[r2][c2] = p
    if p[1] == "K":
        kings[p[0]] = (r2, c2)
    return p, cap


def unmake(board, kings, m, p, cap):
    r, c, r2, c2 = m
    board[r][c] = p
    board[r2][c2] = cap
    if p[1] == "K":
        kings[p[0]] = (r, c)


def order_key(board):
    def key(m):
        cap = board[m[2]][m[3]]
        if cap:
            return -(VAL[cap[1]] * 10 - VAL[board[m[0]][m[1]][1]])
        return 0
    return key


class TimeUp(Exception):
    pass


class Engine:
    def __init__(self, qdepth, deadline, style=None):
        self.qdepth = qdepth        # 0 - без поиска взятий в конце
        self.deadline = deadline
        self.style = style          # поправки оценки под стиль игрока (или None)
        self.nodes = 0

    def tick(self):
        self.nodes += 1
        if self.nodes & 127 == 0 and time.time() > self.deadline:
            raise TimeUp()

    def qsearch(self, board, kings, color, alpha, beta, qd):
        self.tick()
        stand = evaluate(board, color, self.style)
        if stand >= beta:
            return stand
        if stand > alpha:
            alpha = stand
        if qd == 0:
            return stand
        moves = gen(board, color, True)
        moves.sort(key=order_key(board))
        enemy = opp(color)
        for m in moves:
            p, cap = make(board, kings, m)
            kr, kc = kings[color]
            if attacked(board, kr, kc, enemy):
                unmake(board, kings, m, p, cap)
                continue
            score = -self.qsearch(board, kings, enemy, -beta, -alpha, qd - 1)
            unmake(board, kings, m, p, cap)
            if score >= beta:
                return score
            if score > alpha:
                alpha = score
        return alpha

    def search(self, board, kings, color, depth, alpha, beta, ply):
        self.tick()
        if depth == 0:
            if self.qdepth:
                return self.qsearch(board, kings, color, alpha, beta, self.qdepth)
            return evaluate(board, color, self.style)
        moves = gen(board, color)
        moves.sort(key=order_key(board))
        enemy = opp(color)
        best = -INF
        any_legal = False
        for m in moves:
            p, cap = make(board, kings, m)
            kr, kc = kings[color]
            if attacked(board, kr, kc, enemy):
                unmake(board, kings, m, p, cap)
                continue
            any_legal = True
            score = -self.search(board, kings, enemy, depth - 1, -beta, -alpha, ply + 1)
            unmake(board, kings, m, p, cap)
            if score > best:
                best = score
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        if not any_legal:
            kr, kc = kings[color]
            if attacked(board, kr, kc, enemy):
                return -MATE + ply
            return 0
        return best


# уровень -> (глубина взятий, секунд на ход, список глубин поиска)
BOT_CFG = {
    2: (0, 1.5, [2]),
    3: (4, 2.2, [1, 2, 3, 4, 5]),
    4: (5, 4.0, list(range(1, 8))),
    5: (6, 6.5, list(range(1, 10))),
    6: (7, 12.0, list(range(1, 14))),      # гроссмейстер
}
BOT_SLIP = {3: 0.14, 4: 0.08, 5: 0.04}    # шанс сыграть не лучший ход (боты «чуть легче»)


def bot_choose(game, level, style=None, time_cap=None):
    """level 1..5 (число звёзд). Играет за сторону game.turn. Возвращает (r, c, r2, c2)."""
    color = game.turn
    moves = []
    for r in range(8):
        for c in range(8):
            p = game.board[r][c]
            if p and p[0] == color:
                for r2, c2 in game.legal(r, c):
                    moves.append((r, c, r2, c2))
    if not moves:
        return None
    random.shuffle(moves)

    if level <= 1:
        caps = [m for m in moves if game.board[m[2]][m[3]]]
        if caps and random.random() < 0.25:
            return max(caps, key=lambda m: VAL[game.board[m[2]][m[3]][1]])
        return moves[0]

    qdepth, seconds, depths = BOT_CFG[min(level, 6)]
    if time_cap is not None:
        seconds = min(seconds, time_cap)
    eng = Engine(qdepth, time.time() + seconds, style)

    roots = []
    for m in moves:
        r, c, r2, c2 = m
        nb = [row[:] for row in game.board]
        apply_move(nb, game.ep, r, c, r2, c2)
        if nb[r2][c2][1] == "P" and r2 in (0, 7):
            nb[r2][c2] = color + "Q"
        kings = {"w": find_king(nb, "w"), "b": find_king(nb, "b")}
        roots.append((m, nb, kings))

    best = moves[0]
    enemy = opp(color)
    for depth in depths:
        alpha = -INF
        cur_best = None
        cur_score = -INF
        try:
            for m, nb, kings in roots:
                a = -INF if level == 2 else alpha
                s = -eng.search(nb, kings, enemy, depth - 1, -INF, -a, 1)
                if level == 2:
                    s += random.randint(-45, 45)
                if s > cur_score:
                    cur_score = s
                    cur_best = m
                if s > alpha:
                    alpha = s
        except TimeUp:
            break
        best = cur_best
        for i, item in enumerate(roots):
            if item[0] == best:
                roots.insert(0, roots.pop(i))
                break
        if cur_score > MATE - 100:
            break
    if level in BOT_SLIP and random.random() < BOT_SLIP[level]:
        try:                                  # иногда выбираем один из трёх лучших ходов
            eng2 = Engine(0, time.time() + 1.0)
            ranked = []
            for m, nb, kings in make_roots(game, moves):
                ranked.append((-eng2.search(nb, kings, enemy, 2, -INF, INF, 1), m))
            ranked.sort(key=lambda x: -x[0])
            if len(ranked) >= 2:
                best = random.choice([m for s_, m in ranked[:3]])
        except TimeUp:
            pass
    return best


def clone_for_bot(game):
    """Лёгкая копия позиции, чтобы бот думал в отдельном потоке и не трогал игру."""
    g = Game.__new__(Game)
    g.board = [row[:] for row in game.board]
    g.turn = game.turn
    g.castle = dict(game.castle)
    g.ep = game.ep
    g.sans = [m[5] for m in getattr(game, "log", []) if m[5]]
    return g


def fallback_move(game):
    for r in range(8):
        for c in range(8):
            p = game.board[r][c]
            if p and p[0] == game.turn:
                m = game.legal(r, c)
                if m:
                    return (r, c, m[0][0], m[0][1])
    return None


# ===================== СПРАВОЧНИКИ (косметика, аватары) =====================
BOARD_KEYS = ["classic", "grass", "colorful", "wooden", "sea"]
PIECE_KEYS = ["classic", "colorful", "wooden"]
BG_KEYS = ["classic", "space", "desert", "white", "stickers", "newyear"]
AVATAR_KEYS = ["default", "ru", "kz", "gb", "de", "in", "cn", "us", "br", "by", "ua", "fr", "it",
               "p_pawn", "p_rook", "p_knight", "p_bishop", "p_queen", "p_king",
               "m_brilliant", "m_best", "m_inaccuracy", "m_blunder", "newyear"]


def sq_name(r, c):
    return FILES[c] + str(8 - r)


def strip_check(s):
    return s.replace("+", "").replace("#", "")


# Дебютная книга: популярные ходы (проверена на соответствие правилам игры).
BOOK_LINES = """
e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3
e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4 Nd6 Bxc6 dxc6 dxe5 Nf5 Qxd8 Kxd8
e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3 d6 O-O O-O Re1 a6 Bb3 Ba7
e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Na5 Bb5 c6 dxc6 bxc6 Be2 h6 Nf3 e4 Ne5 Bd6
e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Nf6 Nxc6 bxc6 e5 Qe7 Qe2 Nd5 c4 Ba6
e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4 d4 d5 Bd3 Nc6 O-O Be7 c4 Nb4 Be2 O-O Nc3 Bf5
e4 e5 Nf3 d6 d4 Nf6 Nc3 Nbd7 Bc4 Be7 O-O O-O Qe2 c6 a4 exd4 Nxd4 Re8
e4 e5 Nc3 Nf6 f4 d5 fxe5 Nxe4 Nf3 Be7 d4 O-O Bd3 f5 exf6 Bxf6
e4 e5 Nf3 Nc6 Nc3 Nf6 Bb5 Bb4 O-O O-O d3 d6 Bg5 Bxc3 bxc3 Qe7 Re1 Nd8
e4 e5 Bc4 Nf6 d3 c6 Nf3 d5 Bb3 Bd6 O-O O-O Nbd2 Nbd7
e4 e5 f4 exf4 Nf3 g5 h4 g4 Ne5 Nf6 Bc4 d5 exd5 Bd6 d4 Nh5
e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5 Nb3 Be6 f3 Be7 Qd2 O-O O-O-O Nbd7 g4 b5
e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 d6 Bg5 e6 Qd2 a6 O-O-O Bd7 f4 Be7 Nf3 b5
e4 c5 Nf3 e6 d4 cxd4 Nxd4 a6 Bd3 Nf6 O-O Qc7 Qe2 d6 c4 g6 Nc3 Bg7 Be3 O-O
e4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7 d3 d6 Be3 Nf6 Qd2 O-O Nge2 Rb8 h3 b5
e4 c5 c3 d5 exd5 Qxd5 d4 Nf6 Nf3 e6 Be2 Nc6 O-O Be7 Na3 cxd4 Nb5 Qd8 Nbxd4 O-O
e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6 Be3 Bg7 f3 O-O Qd2 Nc6 Bc4 Bd7 O-O-O Rc8
e4 e6 d4 d5 Nc3 Nf6 Bg5 Be7 e5 Nfd7 Bxe7 Qxe7 f4 O-O Nf3 c5 Qd2 Nc6 O-O-O a6
e4 e6 d4 d5 Nc3 Bb4 e5 c5 a3 Bxc3 bxc3 Ne7 Qg4 O-O Bd3 Nbc6 Qh5 Ng6 Nf3 Qc7
e4 e6 d4 d5 Nd2 Nf6 e5 Nfd7 Bd3 c5 c3 Nc6 Ne2 cxd4 cxd4 f6 exf6 Nxf6 Nf3 Bd6
e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 h4 h6 Nf3 Nd7 h5 Bh7 Bd3 Bxd3 Qxd3 e6 Bf4 Qa5
e4 c6 d4 d5 e5 Bf5 Nf3 e6 Be2 Nd7 O-O Ne7 Na3 h6 c4 dxc4 Nxc4 Nd5
e4 d5 exd5 Qxd5 Nc3 Qa5 d4 Nf6 Nf3 c6 Bc4 Bf5 Bd2 e6 Nd5 Qd8 Nxf6 Qxf6
e4 d6 d4 Nf6 Nc3 g6 f4 Bg7 Nf3 O-O Be2 c5 dxc5 Qa5 O-O Qxc5 Kh1 Nc6
e4 g6 d4 Bg7 Nc3 d6 Be3 a6 Qd2 Nd7 f3 b5 Nge2 Ngf6 Bh6 O-O
e4 Nf6 e5 Nd5 d4 d6 Nf3 Bg4 Be2 e6 O-O Be7 c4 Nb6 Nc3 O-O h3 Bh5
d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 h6 Bh4 b6 cxd5 exd5 Bd3 Bb7 O-O Nbd7
d4 d5 c4 dxc4 Nf3 Nf6 e3 e6 Bxc4 c5 O-O a6 a4 Nc6 Qe2 cxd4 Rd1 Be7 exd4 O-O Nc3 Nd5
d4 d5 c4 c6 Nf3 Nf6 Nc3 dxc4 a4 Bf5 e3 e6 Bxc4 Bb4 O-O Nbd7 Qe2 Bg6 e4 O-O
d4 d5 c4 c6 Nf3 Nf6 e3 e6 Nbd2 Nbd7 Bd3 dxc4 Bxc4 b5 Bd3 Bd6 O-O O-O e4 e5
d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 O-O Nc6 d5 Ne7 Ne1 Nd7 Be3 f5 f3 f4
d4 Nf6 c4 e6 Nc3 Bb4 e3 O-O Bd3 d5 Nf3 c5 O-O Nc6 a3 Bxc3 bxc3 dxc4 Bxc4 Qc7 Qe2 e5
d4 Nf6 c4 e6 Nf3 b6 g3 Ba6 b3 Bb4 Bd2 Be7 Bg2 c6 Bc3 d5 Ne5 Nfd7 Nxd7 Nxd7 Nd2 O-O e4 dxe4 Nxe4 Bb7
d4 Nf6 c4 g6 g3 Bg7 Bg2 O-O Nc3 d6 Nf3 Nbd7 O-O e5 e4 c6 h3 Qb6 Re1 exd4 Nxd4 Re8
d4 Nf6 Nf3 e6 Bf4 c5 e3 Nc6 Nbd2 cxd4 exd4 Bb4 c3 Qe7 Bd3 d6 Qc2
d4 d5 Nf3 Nf6 Bf4 e6 e3 Bd6 Bg3 O-O Nbd2 c5 c3 Nc6 Bd3 Qe7 Ne5 Nd7
d4 d5 Bf4 Nf6 e3 c5 c3 Nc6 Nd2 e6 Ngf3 Bd6 Bg3 O-O Bd3 Qe7 O-O Bd7
c4 e5 Nc3 Nf6 Nf3 Nc6 g3 d5 cxd5 Nxd5 Bg2 Nb6 O-O Be7 d3 O-O a3 Be6
c4 c5 Nf3 Nf6 Nc3 e6 g3 b6 Bg2 Bb7 O-O Be7 d4 cxd4 Qxd4 d6 Rd1 a6
Nf3 d5 g3 Nf6 Bg2 e6 O-O Be7 d3 O-O Nbd2 c5 e4 Nc6 Re1 b5 e5 Nd7
Nf3 Nf6 c4 g6 Nc3 Bg7 e4 d6 d4 O-O Be2 e5 O-O Nc6 d5 Ne7 Ne1 Nd7
d4 f5 g3 Nf6 Bg2 e6 Nf3 Be7 O-O O-O c4 d6 Nc3 Qe8 Qc2 Qh5 b3 Nc6
d4 Nf6 Nf3 g6 g3 Bg7 Bg2 O-O O-O d6 c4 Nbd7 Nc3 e5 e4 c6 h3 Qb6
d4 d5 e3 Nf6 Bd3 e6 Nf3 c5 b3 Nc6 O-O Bd6 Bb2 O-O Nbd2 b6 c4 Bb7
d4 Nf6 c4 e6 g3 d5 Bg2 Be7 Nf3 O-O O-O dxc4 Qc2 a6 a4 Bd7 Qxc4 Bc6 Bg5 Bxf3
e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Nxe4 d4 b5 Bb3 d5 dxe5 Be6 c3 Bc5 Nbd2 O-O Bc2 Bf5
e4 e5 Nf3 Nc6 Bb5 a6 Ba4 d6 c3 Bd7 d4 Nge7 Bb3 h6 Nbd2 Ng6
e4 e5 Nf3 Nc6 d4 exd4 Bc4 Bc5 c3 Nf6 e5 d5 Bb5 Ne4 cxd4 Bb6
e4 e6 d4 d5 e5 c5 c3 Nc6 Nf3 Qb6 a3 c4 Nbd2 Na5 Be2 Bd7 O-O Ne7
e4 c5 Nf3 d6 Bb5 Bd7 Bxd7 Qxd7 c4 Nc6 Nc3 Nf6 O-O g6 d4 cxd4 Nxd4 Bg7
e4 c5 Nf3 Nc6 Bb5 g6 O-O Bg7 Re1 Nf6 c3 O-O d4 cxd4 cxd4 d5 e5 Ne4
d4 e6 c4 Nf6 Nc3 Bb4 Qc2 O-O a3 Bxc3 Qxc3 b6 Bg5 Bb7 e3 d6 f3 Nbd7
d4 Nf6 c4 e6 Nc3 d5 cxd5 exd5 Bg5 Be7 e3 O-O Bd3 Nbd7 Nge2 Re8 O-O Nf8
d4 d5 c4 e6 Nf3 Nf6 g3 Be7 Bg2 O-O O-O dxc4 Qc2 a6 Qxc4 b5 Qc2 Bb7 Bd2 Be4
"""
BOOK_PREFIXES = set()
for _line in BOOK_LINES.strip().split("\n"):
    _toks = _line.split()
    for _i in range(1, len(_toks) + 1):
        BOOK_PREFIXES.add(tuple(_toks[:_i]))


def is_book(sans_upto):
    """True, если партия до этого хода (включительно) идёт по известной дебютной линии."""
    return tuple(strip_check(s) for s in sans_upto) in BOOK_PREFIXES


# ===================== РАЗБОР ПАРТИИ =====================
REVIEW_SECONDS = 0.7     # сколько секунд движок думает над каждой позицией
REFINE_SECONDS = 2.5     # перепроверка найденных ошибок и сильных ходов
INACC_LOSS = 8.0         # потеря шанса на победу (в %) для «неточности»
MISTAKE_LOSS = 18.0      # ... для «ошибки»
BLUNDER_LOSS = 30.0      # ... для «грубой ошибки»
SAC_MIN = 200            # какая жертва материала нужна для «бриллиантового» хода
GREAT_GAP = 150          # «отличный ход»: все остальные ходы хуже минимум на столько
BEST_GAP = 70            # «отличный ход» (звезда): остальные ходы хуже минимум на столько


def cp_clamp(s):
    return max(-1500, min(1500, s))


def win_pct(cp):
    """Шанс на победу в процентах по оценке в сотых долях пешки."""
    return 100.0 / (1.0 + math.exp(-0.004 * cp))


def legal_moves_list(g):
    out = []
    for r in range(8):
        for c in range(8):
            p = g.board[r][c]
            if p and p[0] == g.turn:
                for r2, c2 in g.legal(r, c):
                    out.append((r, c, r2, c2))
    return out


def make_roots(g, moves):
    color = g.turn
    roots = []
    for m in moves:
        r, c, r2, c2 = m
        nb = [row[:] for row in g.board]
        apply_move(nb, g.ep, r, c, r2, c2)
        if nb[r2][c2][1] == "P" and r2 in (0, 7):
            nb[r2][c2] = color + "Q"
        kings = {"w": find_king(nb, "w"), "b": find_king(nb, "b")}
        roots.append((m, nb, kings))
    return roots


def analyse(g, seconds, max_depth=8):
    """Оценка позиции для стороны, которая ходит.
    Возвращает (лучший ход, оценка, достигнутая глубина)."""
    moves = legal_moves_list(g)
    if not moves:
        return None, (-MATE if in_check(g.board, g.turn) else 0), 0
    eng = Engine(4, time.time() + seconds)
    roots = make_roots(g, moves)
    key = order_key(g.board)
    roots.sort(key=lambda it: key(it[0]))
    enemy = opp(g.turn)
    best = roots[0][0]
    best_score = None
    depth_done = 0
    for depth in range(1, max_depth + 1):
        alpha = -INF
        cur_best = None
        cur = -INF
        try:
            for m, nb, kings in roots:
                s = -eng.search(nb, kings, enemy, depth - 1, -INF, -alpha, 1)
                if s > cur:
                    cur = s
                    cur_best = m
                if s > alpha:
                    alpha = s
        except TimeUp:
            break
        best, best_score, depth_done = cur_best, cur, depth
        for i, item in enumerate(roots):
            if item[0] == best:
                roots.insert(0, roots.pop(i))
                break
        if abs(best_score) > MATE - 100:
            break
    if best_score is None:
        best_score = evaluate(g.board, g.turn)
    return best, best_score, depth_done


def is_only_move(g, played, best_score, depth, seconds, gap=None):
    """True, если все остальные ходы заметно (на gap) хуже сыгранного."""
    gap = GREAT_GAP if gap is None else gap
    moves = legal_moves_list(g)
    if len(moves) < 2:
        return False
    t = best_score - gap
    eng = Engine(4, time.time() + seconds)
    roots = make_roots(g, [m for m in moves if m != played])
    enemy = opp(g.turn)
    try:
        for m, nb, kings in roots:
            s = -eng.search(nb, kings, enemy, depth - 1, -t, -(t - 1), 1)
            if s >= t:
                return False
    except TimeUp:
        return False
    return True


def material_balance(board, color):
    s = 0
    for row in board:
        for p in row:
            if p:
                s += VAL[p[1]] if p[0] == color else -VAL[p[1]]
    return s


def qmat(board, color, alpha, beta, qd):
    """Материал после цепочки взятий (сторона color ходит)."""
    stand = material_balance(board, color)
    if qd == 0 or stand >= beta:
        return stand
    if stand > alpha:
        alpha = stand
    moves = [m for m in gen(board, color, True) if board[m[2]][m[3]][1] != "K"]
    moves.sort(key=order_key(board))
    for r, c, r2, c2 in moves:
        p = board[r][c]
        cap = board[r2][c2]
        board[r2][c2] = p
        board[r][c] = None
        k = (r2, c2) if p[1] == "K" else find_king(board, color)
        if k is not None and attacked(board, k[0], k[1], opp(color)):
            sc = None                      # запрещённый ход: свой король остался бы под боем
        else:
            sc = -qmat(board, opp(color), -beta, -alpha, qd - 1)
        board[r][c] = p
        board[r2][c2] = cap
        if sc is None:
            continue
        if sc >= beta:
            return sc
        if sc > alpha:
            alpha = sc
    return alpha


def sacrifice_amount(g0, g1, mover):
    """Сколько материала отдаёт ход (после ответных взятий). Отрицательное - выигрывает."""
    before = material_balance(g0.board, mover)
    b = [row[:] for row in g1.board]
    after = -qmat(b, opp(mover), -INF, INF, 6)
    return before - after


def best_promo(g0, move, secs):
    """В какую фигуру лучше превратить пешку (оценка поиском для каждой фигуры)."""
    r, c, r2, c2 = move[:4]
    color = g0.turn
    best_piece, best_val = "Q", None
    for piece in "QNRB":
        nb = [row[:] for row in g0.board]
        apply_move(nb, g0.ep, r, c, r2, c2)
        nb[r2][c2] = color + piece
        g = Game.__new__(Game)
        g.board = nb
        g.turn = opp(color)
        g.castle = dict(g0.castle)
        g.ep = None
        _, score, _ = analyse(g, secs)
        v = -score
        if best_val is None or v > best_val + 5:      # при равной оценке остаётся ферзь
            best_piece, best_val = piece, v
    return best_piece


def make_hint(g0, best, secs):
    """Подсказка «как лучше было сыграть»: фигура и клетки, рокировка или превращение пешки."""
    r, c, r2, c2 = best[:4]
    t = g0.board[r][c][1]
    if t == "K" and abs(c2 - c) == 2:
        return {"kind": "castle", "side": "O-O" if c2 == 6 else "O-O-O"}
    if t == "P" and r2 in (0, 7):
        return {"kind": "promo", "from": sq_name(r, c), "to": sq_name(r2, c2),
                "piece": best_promo(g0, best, secs / 3.0)}
    return {"kind": "move", "piece": t, "from": sq_name(r, c), "to": sq_name(r2, c2)}


def judge_move(g0, g1, r0, r1, move, prev_move, ply, secs, book=False):
    """Оценка хода. r0 / r1 - результаты analyse для позиции до и после хода.
    Возвращает (метка, подсказка). Метки: book, brilliant, great, best, inaccuracy,
    mistake, blunder или None (обычный ход). Подсказка - только для ошибок."""
    if book:
        return "book", None
    mover = g0.turn
    best = r0["best"]
    best_cp = cp_clamp(r0["score"])
    played_cp = cp_clamp(-r1["score"])
    played = tuple(move[:4])
    promo = move[4] if len(move) > 4 else ""
    # движок считает превращение в ферзя; другое превращение сравниваем по оценкам
    is_best = best is not None and tuple(best[:4]) == played and promo in ("", "Q")
    loss = 0.0 if is_best else max(0.0, win_pct(best_cp) - win_pct(played_cp))
    mark = None
    if loss >= BLUNDER_LOSS:
        mark = "blunder"
    elif loss >= MISTAKE_LOSS:
        if ply >= 4:
            mark = "mistake"
    elif loss >= INACC_LOSS:
        if ply >= 8:
            mark = "inaccuracy"
    if mark is not None:
        hint = None
        if best is not None:
            try:
                hint = make_hint(g0, best, secs)
            except Exception:
                hint = None
        return mark, hint
    if loss <= 3.0:
        sac = sacrifice_amount(g0, g1, mover)
        if sac >= SAC_MIN and played_cp >= 0 and material_balance(g0.board, mover) < 600:
            return "brilliant", None
        if sac > -250 and r0["depth"] >= 2 and -500 <= best_cp <= 700:
            recapture = (prev_move is not None
                         and (prev_move[2], prev_move[3]) == (move[2], move[3])
                         and g0.board[move[2]][move[3]] is not None)
            if not recapture and is_only_move(g0, played, r0["score"], r0["depth"], secs, BEST_GAP):
                if -300 <= best_cp <= 400 and \
                        is_only_move(g0, played, r0["score"], r0["depth"], secs, GREAT_GAP):
                    return "great", None
                return "best", None
    return None, None


def positions_from_game(game):
    """Позиции до каждого хода + итоговая позиция (лёгкие копии)."""
    out = []
    for snap in game.history:
        g = Game.__new__(Game)
        g.board = [row[:] for row in snap[0]]
        g.turn = snap[1]
        g.castle = dict(snap[2])
        g.ep = snap[3]
        out.append(g)
    out.append(clone_for_bot(game))
    return out


def analyse_game(positions, moves, job):
    """Фоновый разбор: заполняет job['marks'] и job['evals'] по мере готовности."""
    n = len(moves)
    res = [None] * (n + 1)
    sans = job.get("sans") or []

    def run(i, secs):
        best, score, depth = analyse(positions[i], secs)
        return {"best": best, "score": score, "depth": depth}

    def put_eval(i):
        s = res[i]["score"]
        job["evals"][i] = s if positions[i].turn == "w" else -s

    try:
        for i in range(n + 1):
            if job["cancel"]:
                return
            res[i] = run(i, REVIEW_SECONDS)
            put_eval(i)
            if i >= 1:
                k = i - 1
                book = len(sans) > k and is_book(sans[:k + 1])
                prev = moves[k - 1] if k > 0 else None
                mark, hint = judge_move(positions[k], positions[i], res[k], res[i],
                                        moves[k], prev, k, REVIEW_SECONDS, book)
                if not book:
                    candidate = sacrifice_amount(positions[k], positions[i], positions[k].turn) >= SAC_MIN
                    if mark in ("inaccuracy", "mistake", "blunder", "brilliant", "great") \
                            or (mark is None and candidate):
                        if job["cancel"]:
                            return
                        res[k] = run(k, REFINE_SECONDS)
                        res[i] = run(i, REFINE_SECONDS)
                        put_eval(k)
                        put_eval(i)
                        mark, hint = judge_move(positions[k], positions[i], res[k], res[i],
                                                moves[k], prev, k, REFINE_SECONDS, False)
                job["marks"][k] = {"mark": mark, "hint": hint}
            job["done"] = i + 1
    except Exception:
        job["error"] = True
    job["finished"] = True


# ===================== ЗАСТАВКА И ЗАГРУЗКА (тайминги) =====================
I_IN0, I_IN1, I_OUT0, I_OUT1, INTRO_TOTAL = 0.8, 3.4, 5.0, 7.6, 8.4
LOAD_KNOTS = [(0.0, 0), (1.2, 6), (2.0, 6), (4.2, 19), (5.0, 19), (7.5, 37), (8.3, 37),
              (10.5, 52), (11.8, 52), (13.8, 68), (14.6, 68), (16.5, 84), (17.3, 84),
              (19.2, 97), (19.8, 97), (21.0, 100)]


def smoothstep(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def intro_alpha(t):
    """Прозрачность надписи на заставке: плавно появляется, держится, плавно исчезает."""
    if t < I_IN0:
        return 0.0
    if t < I_IN1:
        return smoothstep((t - I_IN0) / (I_IN1 - I_IN0))
    if t < I_OUT0:
        return 1.0
    if t < I_OUT1:
        return 1.0 - smoothstep((t - I_OUT0) / (I_OUT1 - I_OUT0))
    return 0.0


def loading_progress(t, total):
    """Процент загрузки: плавно растёт с небольшими остановками, к концу доходит до 100."""
    tt = t * 21.0 / float(total)
    if tt <= LOAD_KNOTS[0][0]:
        return float(LOAD_KNOTS[0][1])
    for (t0, p0), (t1, p1) in zip(LOAD_KNOTS, LOAD_KNOTS[1:]):
        if tt <= t1:
            if p1 == p0:
                return float(p0)
            return p0 + (p1 - p0) * smoothstep((tt - t0) / (t1 - t0))
    return 100.0


def pad_samples(sr, dur=3.4):
    """Тихий протяжный спокойный звук: мягкий аккорд, плавно нарастает и затихает."""
    parts = [(196.0, 1.0), (197.3, 0.8), (293.66, 0.7), (392.0, 0.55), (493.88, 0.35)]
    total = sum(a for f, a in parts)
    n = int(sr * dur)
    out = []
    for i in range(n):
        t = i / float(sr)
        env = math.sin(math.pi * t / dur) ** 2
        v = sum(a * math.sin(2 * math.pi * f * t) for f, a in parts) / total
        out.append(int(32767 * 0.30 * env * v))
    return out


# ===================== ИГРА СО ЗВЁЗДАМИ (боты со стилем известных шахматистов) =====================
STAR_ORDER = ["carlsen", "nakamura", "gukesh"]
# delay - сколько секунд «думает» (темп), book_delay - ход из дебютной книги, q - глубина поиска взятий,
# style - поправки оценки (agg - атака на короля, sol - прочность, pair - пара слонов, open - открытые линии),
# book_w - какие дебютные ходы предпочитает.
STAR_BOTS = {
    "carlsen": {
        "ru": "Магнус Карлсен", "en": "Magnus Carlsen", "short": ("Магнус", "Magnus"),
        "initials": "MC", "color": (60, 110, 190),
        "desc": ("Универсал: позиционная игра, терпеливый темп",
                 "All-rounder: positional play, patient tempo"),
        "delay": (3.0, 9.0), "book_delay": (0.6, 1.6), "q": 7, "slip": 0.0,
        "style": {"agg": 1, "sol": 2, "pair": 20, "open": 8},
        "book_w": {"e4": 3, "d4": 3, "Nf3": 2, "c4": 1, "e5": 3, "c5": 3, "e6": 1},
    },
    "nakamura": {
        "ru": "Хикару Накамура", "en": "Hikaru Nakamura", "short": ("Хикару", "Hikaru"),
        "initials": "HN", "color": (190, 60, 60),
        "desc": ("Агрессивный блиц-стиль, быстрые ходы",
                 "Aggressive blitz style, fast moves"),
        "delay": (1.2, 3.5), "book_delay": (0.3, 0.9), "q": 6, "slip": 0.03,
        "style": {"agg": 3, "sol": 0, "pair": 10, "open": 6},
        "book_w": {"e4": 6, "d4": 2, "Nf3": 1, "c4": 0.3, "c5": 4, "e5": 3, "c6": 1, "Bc4": 3, "f4": 1.5},
    },
    "gukesh": {
        "ru": "Гукеш Доммараджу", "en": "Gukesh Dommaraju", "short": ("Гукеш", "Gukesh"),
        "initials": "DG", "color": (225, 135, 40),
        "desc": ("Точный расчёт, спокойная надёжная игра",
                 "Precise calculation, calm and solid"),
        "delay": (3.5, 10.0), "book_delay": (0.8, 2.0), "q": 6, "slip": 0.0,
        "style": {"agg": 1, "sol": 3, "pair": 18, "open": 8},
        "book_w": {"e4": 3, "d4": 4, "Nf3": 1, "c4": 1, "e5": 3, "c5": 2, "e6": 2, "Nf6": 3,
                   "g3": 2, "Nc3": 2},
    },
}


def style_bonus(board, st):
    """Поправка к оценке под стиль игрока (в сотых пешки, с точки зрения белых)."""
    agg = st.get("agg", 0)
    sol = st.get("sol", 0)
    pair = st.get("pair", 0)
    opn = st.get("open", 0)
    wk = bk = None
    pieces = []
    pawns = {"w": [0] * 8, "b": [0] * 8}
    bishops = {"w": 0, "b": 0}
    for r in range(8):
        for c in range(8):
            p = board[r][c]
            if p is None:
                continue
            col, t = p[0], p[1]
            if t == "K":
                if col == "w":
                    wk = (r, c)
                else:
                    bk = (r, c)
            elif t == "P":
                pawns[col][c] += 1
            else:
                pieces.append((col, t, r, c))
                if t == "B":
                    bishops[col] += 1
    s = 0
    for col, t, r, c in pieces:
        sign = 1 if col == "w" else -1
        if agg:                                    # фигуры ближе к королю соперника
            ek = bk if col == "w" else wk
            if ek:
                d = max(abs(r - ek[0]), abs(c - ek[1]))
                s += sign * (agg * (7 - d) * (3 if t == "Q" else 2)) // 2
        if opn and t == "R" and pawns[col][c] == 0:
            other = "b" if col == "w" else "w"
            s += sign * opn * (2 if pawns[other][c] == 0 else 1)
    if pair:
        if bishops["w"] >= 2:
            s += pair
        if bishops["b"] >= 2:
            s -= pair
    if sol:
        for col, king in (("w", wk), ("b", bk)):
            sign = 1 if col == "w" else -1
            for f in range(8):
                if pawns[col][f] > 1:              # сдвоенные пешки
                    s -= sign * sol * 4 * (pawns[col][f] - 1)
            if king:
                dr = -1 if col == "w" else 1
                for dc in (-1, 0, 1):
                    rr, cc = king[0] + dr, king[1] + dc
                    if 0 <= rr < 8 and 0 <= cc < 8 and board[rr][cc] == col + "P":
                        s += sign * sol * 3        # пешечный щит
    return s


def star_book_move(game, cfg):
    """Ход из дебютной книги с учётом любимых дебютов игрока (или None, если книга кончилась)."""
    sans = getattr(game, "sans", [])
    if len(sans) > 24:
        return None
    prefix = tuple(strip_check(s) for s in sans)
    n = len(prefix)
    nxt = {}
    for p in BOOK_PREFIXES:
        if len(p) == n + 1 and p[:n] == prefix:
            nxt[p[-1]] = nxt.get(p[-1], 0) + 1
    if not nxt:
        return None
    w = cfg["book_w"]
    items = [(san, cnt * w.get(san, 1.0)) for san, cnt in nxt.items()]
    total = sum(x for _, x in items)
    if total <= 0:
        return None
    pick = random.uniform(0, total)
    san = items[-1][0]
    acc = 0.0
    for name, wt in items:
        acc += wt
        if pick <= acc:
            san = name
            break
    for m in legal_moves_list(game):
        if strip_check(game.san_prefix(*m)) == san:
            return m
    return None


def bot_choose_star(game, key):
    """Ход «звезды». Возвращает (ход, сколько секунд выдерживать паузу для похожего темпа)."""
    cfg = STAR_BOTS[key]
    moves = legal_moves_list(game)
    if not moves:
        return None, 0.0
    bm = star_book_move(game, cfg)
    if bm:
        lo, hi = cfg["book_delay"]
        return bm, random.uniform(lo, hi)
    lo, hi = cfg["delay"]
    complexity = min(1.0, len(moves) / 38.0)
    think = lo + (hi - lo) * complexity * random.uniform(0.55, 1.0)
    eng = Engine(cfg["q"], time.time() + think, cfg["style"])
    random.shuffle(moves)
    roots = make_roots(game, moves)
    kf = order_key(game.board)
    roots.sort(key=lambda it: kf(it[0]))
    enemy = opp(game.turn)
    best = roots[0][0]
    for depth in range(1, 15):
        alpha = -INF
        cur_best = None
        cur = -INF
        try:
            for m, nb, kings in roots:
                s = -eng.search(nb, kings, enemy, depth - 1, -INF, -alpha, 1)
                if s > cur:
                    cur = s
                    cur_best = m
                if s > alpha:
                    alpha = s
        except TimeUp:
            break
        best = cur_best
        for i, item in enumerate(roots):
            if item[0] == best:
                roots.insert(0, roots.pop(i))
                break
        if cur > MATE - 100:
            break
    if cfg["slip"] and random.random() < cfg["slip"]:
        try:                                       # блиц: иногда не лучший из трёх лучших
            eng2 = Engine(0, time.time() + 1.0, cfg["style"])
            ranked = []
            for m, nb, kings in make_roots(game, moves):
                ranked.append((-eng2.search(nb, kings, enemy, 2, -INF, INF, 1), m))
            ranked.sort(key=lambda x: -x[0])
            if len(ranked) >= 2:
                best = random.choice([m for s_, m in ranked[:3]])
        except TimeUp:
            pass
    return best, think


# ===================== ТРЕНЕР, ИСПЫТАНИЯ, ВРЕМЯ =====================
TIME_CONTROLS = {"blitz": 180, "rapid": 600}      # секунд на партию каждому игроку
EFFECT_KEYS = ["none", "shrink", "candy"]
UNLOCK_KEYS = ["fx_candy", "av_newyear", "bg_newyear"]

PIECE_ACC = {"Q": ("ферзя", "queen"), "R": ("ладью", "rook"), "B": ("слона", "bishop"),
             "N": ("коня", "knight"), "K": ("короля", "king"), "P": ("пешку", "pawn")}


def hanging_pieces(board, color):
    """Фигуры color (не король и не пешки) под боем и без защиты."""
    enemy = opp(color)
    out = []
    for r in range(8):
        for c in range(8):
            p = board[r][c]
            if p and p[0] == color and p[1] in "NBRQ":
                if attacked(board, r, c, enemy) and not attacked(board, r, c, color):
                    out.append((r, c))
    return out


def coach_text(g, best, score):
    """Косвенная подсказка тренера: что стоит заметить, но не сам ход. Возвращает (ru, en)."""
    color = g.turn
    board = g.board
    enemy = opp(color)
    if in_check(board, color):
        return ("Тебе шах! Подумай, как от него защититься.",
                "You are in check! Think how to get out of it.")
    if best is None:
        return ("Подумай над позицией.", "Think about the position.")
    r, c, r2, c2 = best[:4]
    t = board[r][c][1]
    target = board[r2][c2]
    gain = VAL[target[1]] if target else (100 if (t == "P" and c != c2) else 0)
    nb = [row[:] for row in board]
    apply_move(nb, g.ep, r, c, r2, c2)
    ply = len(getattr(g, "sans", []))
    if score > MATE - 100:
        return ("Похоже, у тебя есть сильная атака на короля. Ищи шахи и угрозы!",
                "You may have a strong attack on the king. Look for checks and threats!")
    if gain >= 100 and not attacked(nb, r2, c2, enemy):
        return ("Соперник оставил фигуру без защиты. Присмотрись к взятиям.",
                "Your opponent left a piece unprotected. Look at the captures.")
    if gain > 0:
        return ("Подумай о размене: он может оказаться выгодным.",
                "Think about a trade: it may turn out to be good for you.")
    if in_check(nb, enemy):
        return ("Есть интересный шах. Присмотрись к королю соперника.",
                "There is an interesting check. Look at the enemy king.")
    if hanging_pieces(board, color):
        return ("Одна из твоих фигур под ударом без защиты. Проверь, все ли они в безопасности.",
                "One of your pieces is attacked and unprotected. Check that all of them are safe.")
    if t == "K" and abs(c2 - c) == 2:
        return ("Твой король ещё в центре. Подумай, как его спрятать.",
                "Your king is still in the centre. Think how to hide it.")
    home = 7 if color == "w" else 0
    if t in "NB" and r == home and ply < 24:
        return ("Пора вводить фигуры в игру. Какая из них ещё стоит дома?",
                "Time to develop your pieces. Which one is still at home?")
    if t == "P" and c2 in (3, 4) and r2 in (3, 4):
        return ("Борьба за центр очень важна. Что можно сделать пешкой?",
                "The fight for the centre is important. What can a pawn do?")
    if t == "P" and r2 in (0, 7):
        return ("Одна из твоих пешек близка к превращению.",
                "One of your pawns is close to promotion.")
    pieces = sum(1 for row in board for p in row if p and p[1] in "NBRQ")
    if t == "K" and pieces <= 4:
        return ("В эндшпиле король - сильная фигура. Подумай о его активности.",
                "In the endgame the king is strong. Think about making it active.")
    ru, en = PIECE_ACC[t]
    return ("Подумай, как лучше использовать %s." % ru,
            "Think about how best to use your %s." % en)


def piece_attacks(board, r, c, tr, tc):
    """Бьёт ли фигура на (r, c) клетку (tr, tc)."""
    p = board[r][c]
    if not p or (r, c) == (tr, tc):
        return False
    col, t = p[0], p[1]
    dr, dc = tr - r, tc - c
    if t == "N":
        return (abs(dr), abs(dc)) in ((1, 2), (2, 1))
    if t == "K":
        return max(abs(dr), abs(dc)) == 1
    if t == "P":
        return dr == (-1 if col == "w" else 1) and abs(dc) == 1
    straight = dr == 0 or dc == 0
    diag = abs(dr) == abs(dc)
    if (t == "R" and not straight) or (t == "B" and not diag) or (t == "Q" and not (straight or diag)):
        return False
    sr = (dr > 0) - (dr < 0)
    sc = (dc > 0) - (dc < 0)
    rr, cc = r + sr, c + sc
    while (rr, cc) != (tr, tc):
        if board[rr][cc] is not None:
            return False
        rr += sr
        cc += sc
    return True


def is_discovered_check(board, ep, m):
    """Ход открывает шах другой фигурой (скрытый шах)."""
    r, c, r2, c2 = m
    color = board[r][c][0]
    nb = [row[:] for row in board]
    apply_move(nb, ep, r, c, r2, c2)
    k = find_king(nb, opp(color))
    return k is not None and attacked(nb, k[0], k[1], color) and not piece_attacks(nb, r2, c2, k[0], k[1])


def discovered_pick(game, best, style):
    """Череп: если есть скрытый шах и он не слишком плох - играет его."""
    color = game.turn
    enemy = opp(color)
    disc = [m for m in legal_moves_list(game) if is_discovered_check(game.board, game.ep, m)]
    if not disc:
        return best
    eng = Engine(0, time.time() + 1.5, style)

    def score(m):
        for _, nb, kings in make_roots(game, [m]):
            return -eng.search(nb, kings, enemy, 3, -INF, INF, 1)
    try:
        base = score(best)
        scored = [(score(m), m) for m in disc]
    except TimeUp:
        return best
    s, m = max(scored, key=lambda x: x[0])
    return m if s >= base - 70 else best


def trap_pick(game, best, style):
    """Тыква: ищет «приманку» - ход, после которого жадное взятие соперника проигрывает."""
    color = game.turn
    enemy = opp(color)
    eng = Engine(2, time.time() + 2.5, style)
    try:
        ranked = []
        for m, nb, kings in make_roots(game, legal_moves_list(game)):
            ranked.append((-eng.search(nb, kings, enemy, 2, -INF, INF, 1), m))
        ranked.sort(key=lambda x: -x[0])
        top = ranked[0][0]
        for s, m in ranked[:6]:
            if s < top - 50:
                break
            nb = [row[:] for row in game.board]
            apply_move(nb, game.ep, m[0], m[1], m[2], m[3])
            caps = []
            for (r, c, r2, c2) in gen(nb, enemy, True):
                tgt = nb[r2][c2]
                if tgt and tgt[0] == color and tgt[1] != "K" and VAL[tgt[1]] >= 300:
                    caps.append((VAL[tgt[1]] * 10 - VAL[nb[r][c][1]], (r, c, r2, c2)))
            if not caps:
                continue
            cap = max(caps)[1]
            nb2 = [row[:] for row in nb]
            apply_move(nb2, None, cap[0], cap[1], cap[2], cap[3])
            kings2 = {"w": find_king(nb2, "w"), "b": find_king(nb2, "b")}
            if kings2["w"] is None or kings2["b"] is None:
                continue
            v = eng.search(nb2, kings2, color, 3, -INF, INF, 1)      # оценка для бота после «клюнувшего» соперника
            if v >= top - 40:
                return m
    except TimeUp:
        pass
    return best


def bot_choose_flavor(game, level, style=None, flavor=None, time_cap=None):
    """Бот с характером: обычный поиск, затем «скрытые шахи» или «ловушки»."""
    mv = bot_choose(game, level, style, time_cap)
    if mv is None or flavor is None:
        return mv
    if flavor == "discovered":
        return discovered_pick(game, mv, style)
    if flavor == "traps":
        return trap_pick(game, mv, style)
    return mv


# боты «Новогоднего испытания»: сложность (3, 4 и 5 звёзд) игроку не показывается
CHAL_BOTS = [
    {"key": "gift", "ru": "Подарок", "en": "Gift", "level": 3, "flavor": None,
     "style": {"agg": 3, "sol": 0, "pair": 6, "open": 5}, "reward": "av_newyear"},
    {"key": "tree", "ru": "Новогодняя ёлка", "en": "Christmas tree", "level": 4, "flavor": "discovered",
     "style": {"agg": 2, "sol": 0, "pair": 8, "open": 6}, "reward": "bg_newyear"},
    {"key": "santa", "ru": "Дед Мороз", "en": "Santa Claus", "level": 5, "flavor": "traps",
     "style": {"agg": 1, "sol": 1, "pair": 10, "open": 6}, "reward": "fx_candy"},
]


# ===================== ЭЛО И ПРОФИЛЬ =====================
def stars_for_elo(elo):
    """0-499: 1 звезда, 500-1499: 2, 1500-3499: 3, 3500-6999: 4, 7000-13499: 5, 13500+: 6."""
    if elo < 500:
        return 1
    if elo < 1500:
        return 2
    if elo < 3500:
        return 3
    if elo < 7000:
        return 4
    if elo < 13500:
        return 5
    return 6


def new_elo(elo, delta):
    return max(0, elo + delta)


DEFAULT_PROFILE = {"nick": "", "elo": 0, "volume": 1.0, "lang": "ru", "rated_pending": False,
                   "board": "classic", "pieces": "classic", "bg": "classic", "bgshow": "all",
                   "avatar": "default", "games": 0, "wins": 0, "losses": 0,
                   "effect": "none", "unlocked": [], "ny_stage": 0, "welcomed": False}


def load_profile(path):
    p = dict(DEFAULT_PROFILE)
    p["unlocked"] = []
    try:
        with open(path) as f:
            d = json.load(f)
        if isinstance(d, dict):
            if isinstance(d.get("nick"), str):
                p["nick"] = d["nick"][:NICK_MAX]
            if isinstance(d.get("elo"), int) and not isinstance(d.get("elo"), bool) and d["elo"] >= 0:
                p["elo"] = d["elo"]
            v = d.get("volume")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                p["volume"] = min(1.0, max(0.0, float(v)))
            if d.get("lang") in ("ru", "en"):
                p["lang"] = d["lang"]
            p["rated_pending"] = bool(d.get("rated_pending", False))
            if d.get("board") in BOARD_KEYS:
                p["board"] = d["board"]
            if d.get("pieces") in PIECE_KEYS:
                p["pieces"] = d["pieces"]
            if d.get("bg") in BG_KEYS:
                p["bg"] = d["bg"]
            if d.get("avatar") in AVATAR_KEYS:
                p["avatar"] = d["avatar"]
            for _k in ("games", "wins", "losses"):
                v = d.get(_k)
                if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                    p[_k] = v
            if d.get("effect") in EFFECT_KEYS:
                p["effect"] = d["effect"]
            if isinstance(d.get("unlocked"), list):
                p["unlocked"] = [k for k in d["unlocked"] if k in UNLOCK_KEYS]
            v = d.get("ny_stage")
            if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 3:
                p["ny_stage"] = v
            ul = p["unlocked"]
            if p["effect"] == "candy" and "fx_candy" not in ul:
                p["effect"] = "none"
            if p["avatar"] == "newyear" and "av_newyear" not in ul:
                p["avatar"] = "default"
            if p["bg"] == "newyear" and "bg_newyear" not in ul:
                p["bg"] = "classic"
            p["welcomed"] = bool(d.get("welcomed", False)) or bool(p["nick"])
            if d.get("bgshow") in ("all", "game", "menus"):
                p["bgshow"] = d["bgshow"]
    except Exception:
        pass
    return p


def save_profile_file(path, p):
    try:
        with open(path, "w") as f:
            json.dump(p, f)
        return True
    except Exception:
        return False


def data_dir():
    pth = os.environ.get("ANDROID_PRIVATE")                  # в APK данные лежат в личной папке приложения
    if pth and os.path.isdir(pth):
        return pth
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except NameError:
        return os.getcwd()


# ===================== ЗВУКИ (синтез) =====================
def synth(freqs, dur, vol=0.5, decay=6.0, noise=0.0, sr=22050):
    """Возвращает список 16-битных отсчётов: сумма синусоид с затуханием и шумом."""
    n = int(sr * dur)
    out = []
    for i in range(n):
        t = i / float(sr)
        env = math.exp(-decay * t / dur)
        v = 0.0
        for f in freqs:
            v += math.sin(2 * math.pi * f * t)
        v /= len(freqs)
        if noise:
            v = v * (1 - noise) + random.uniform(-1, 1) * noise
        out.append(int(32767 * vol * env * v))
    return out


def build_sound_samples(sr=22050):
    gap = [0] * int(sr * 0.03)
    return {
        "move": synth([190, 380], 0.07, 0.6, 7, 0.45, sr),
        "capture": synth([140, 280], 0.12, 0.9, 6, 0.55, sr),
        "check": synth([700], 0.12, 0.45, 4, 0, sr) + gap + synth([940], 0.16, 0.45, 4, 0, sr),
        "mate": (synth([523], 0.16, 0.5, 3, 0, sr) + synth([440], 0.16, 0.5, 3, 0, sr)
                 + synth([392, 494, 587], 0.5, 0.5, 3, 0, sr)),
        "stalemate": synth([392], 0.2, 0.45, 3, 0, sr) + gap + synth([392], 0.3, 0.45, 4, 0, sr),
        "click": synth([1100, 2200], 0.03, 0.22, 8, 0.1, sr),
        "pad": pad_samples(sr),
        "deny": synth([170, 120], 0.10, 0.5, 5, 0.25, sr) + gap + synth([150, 100], 0.14, 0.5, 5, 0.25, sr),
    }


# ===================== ФИГУРЫ (рисуются кодом) =====================
# Координаты в долях клетки, центр (0, 0), ось Y вниз.
_BASE = ("poly", [(-0.30, 0.42), (0.30, 0.42), (0.27, 0.32), (-0.27, 0.32)])
_COLLAR = ("poly", [(-0.15, -0.04), (0.15, -0.04), (0.15, 0.03), (-0.15, 0.03)])
_BODY_Q = ("poly", [(-0.20, 0.32), (0.20, 0.32), (0.10, -0.08), (-0.10, -0.08)])

SHAPES = {
    "P": [
        ("circ", (0, -0.17, 0.15)),
        ("poly", [(-0.12, -0.05), (0.12, -0.05), (0.12, 0.03), (-0.12, 0.03)]),
        ("poly", [(-0.09, 0.03), (0.09, 0.03), (0.17, 0.32), (-0.17, 0.32)]),
        _BASE,
    ],
    "R": [
        ("poly", [(-0.20, 0.32), (0.20, 0.32), (0.15, -0.12), (-0.15, -0.12)]),
        ("poly", [(-0.24, -0.34), (-0.12, -0.34), (-0.12, -0.28), (-0.04, -0.28),
                  (-0.04, -0.34), (0.04, -0.34), (0.04, -0.28), (0.12, -0.28),
                  (0.12, -0.34), (0.24, -0.34), (0.24, -0.12), (-0.24, -0.12)]),
        _BASE,
    ],
    "N": [
        ("poly", [(0.24, 0.32), (0.24, 0.02), (0.18, -0.18), (0.12, -0.36),
                  (0.05, -0.30), (0.0, -0.40), (-0.07, -0.30), (-0.26, -0.10),
                  (-0.30, 0.0), (-0.20, 0.07), (-0.10, 0.0), (-0.10, 0.10),
                  (-0.24, 0.32)]),
        _BASE,
    ],
    "B": [
        ("poly", [(0, -0.38), (0.13, -0.16), (0.10, -0.04), (-0.10, -0.04), (-0.13, -0.16)]),
        ("circ", (0, -0.40, 0.04)),
        _COLLAR,
        ("poly", [(-0.09, 0.03), (0.09, 0.03), (0.17, 0.32), (-0.17, 0.32)]),
        _BASE,
    ],
    "Q": [
        _BODY_Q,
        ("poly", [(-0.24, -0.08), (-0.26, -0.30), (-0.13, -0.18), (-0.07, -0.36),
                  (0, -0.18), (0.07, -0.36), (0.13, -0.18), (0.26, -0.30), (0.24, -0.08)]),
        ("circ", (-0.26, -0.32, 0.035)),
        ("circ", (-0.07, -0.38, 0.035)),
        ("circ", (0.07, -0.38, 0.035)),
        ("circ", (0.26, -0.32, 0.035)),
        _BASE,
    ],
    "K": [
        _BODY_Q,
        ("poly", [(-0.20, -0.04), (-0.22, -0.20), (-0.08, -0.14), (0, -0.22),
                  (0.08, -0.14), (0.22, -0.20), (0.20, -0.04)]),
        ("poly", [(-0.03, -0.42), (0.03, -0.42), (0.03, -0.20), (-0.03, -0.20)]),
        ("poly", [(-0.09, -0.36), (0.09, -0.36), (0.09, -0.30), (-0.09, -0.30)]),
        _BASE,
    ],
}

DETAILS = {
    "N": [("dot", (-0.06, -0.19, 0.03))],
    "B": [("line", (0.03, -0.28), (-0.05, -0.14))],
    "P": [("line", (-0.10, 0.12), (0.10, 0.12))],
    "R": [("line", (-0.17, -0.02), (0.17, -0.02))],
    "Q": [("line", (-0.14, 0.12), (0.14, 0.12))],
    "K": [("line", (-0.14, 0.12), (0.14, 0.12))],
}


# ===================== ИНТЕРФЕЙС =====================
try:
    pygame.mixer.pre_init(22050, -16, 1, 512)
except Exception:
    pass
pygame.init()
screen = pygame.display.set_mode((0, 0))
pygame.display.set_caption("Chess")
W, H = screen.get_size()
clock = pygame.time.Clock()

FONT_PATHS = [
    "/system/fonts/Roboto-Regular.ttf",
    "/system/fonts/NotoSans-Regular.ttf",
    "/system/fonts/DroidSans.ttf",
    "/system/fonts/DejaVuSans.ttf",
]


def load_font(size):
    for path in FONT_PATHS:
        if os.path.exists(path):
            try:
                return pygame.font.Font(path, size)
            except Exception:
                pass
    return pygame.font.Font(None, size)


_test = load_font(20)
try:
    RU_AVAILABLE = _test.metrics("Ж")[0] is not None
except Exception:
    RU_AVAILABLE = False

PROFILE_FILE = os.path.join(data_dir(), "chess_profile.json")
SAVE_FILE = os.path.join(data_dir(), "chess_save.json")
profile = load_profile(PROFILE_FILE)
LANG = profile["lang"] if RU_AVAILABLE else "en"


def T(ru, en):
    return ru if LANG == "ru" else en


def save_profile():
    return save_profile_file(PROFILE_FILE, profile)


cell = int(min(W // 8, (H * 0.78) // 8))
ox = (W - 8 * cell) // 2
oy = (H - 8 * cell) // 2

font_text = load_font(max(18, int(cell * 0.42)))
font_title = load_font(max(30, int(cell * 0.8)))
font_small = load_font(max(12, int(cell * 0.2)))
font_mid = load_font(max(14, int(cell * 0.3)))
font_icon = load_font(max(12, int(cell * 0.26)))
font_logo = load_font(max(34, int(cell * 1.05)))
font_intro = load_font(max(30, int(cell * 0.95)))
font_intro_small = load_font(max(18, int(cell * 0.42)))

LIGHT = (240, 217, 181)
DARK = (181, 136, 99)
BG = (38, 36, 33)
BTN = (90, 90, 90)
GOLD = (255, 200, 40)
RED = (225, 45, 45)
GREEN = (50, 190, 80)
WHITE = (255, 255, 255)
SKY = (135, 206, 235)       # цвет неба (подсветка королей после пата)

# метки разбора: ключ -> (символ, цвет, название RU, название EN)
MARKS = {
    "brilliant": ("!!", (27, 172, 166), "Бриллиантовый ход", "Brilliant move"),
    "great": ("!", (92, 139, 176), "Сильный ход", "Great move"),
    "best": ("*", (150, 188, 75), "Отличный ход", "Excellent move"),
    "book": ("B", (166, 120, 76), "Ход, который сделали бы многие", "A move many would play"),
    "inaccuracy": ("?!", (247, 199, 34), "Неточность", "Inaccuracy"),
    "mistake": ("?", (229, 143, 42), "Ошибка", "Mistake"),
    "blunder": ("??", (202, 52, 49), "Грубая ошибка", "Blunder"),
}

# ---------- звук ----------
SND = {}


SND_GAIN = {"click": 0.45, "pad": 0.8, "deny": 0.7}      # «click» тише остальных звуков


def apply_volume():
    for name, s in SND.items():
        try:
            s.set_volume(profile["volume"] * SND_GAIN.get(name, 1.0))
        except Exception:
            pass


def init_sound():
    try:
        info = pygame.mixer.get_init()
        if not info:
            pygame.mixer.init(22050, -16, 1, 512)
            info = pygame.mixer.get_init()
        if not info:
            return
        sr, fmt, ch = info
        if fmt != -16:
            return
        import array
        for name, samples in build_sound_samples(sr).items():
            if ch == 2:
                samples = [x for s in samples for x in (s, s)]
            elif ch != 1:
                return
            SND[name] = pygame.mixer.Sound(buffer=array.array("h", samples).tobytes())
        apply_volume()
    except Exception:
        SND.clear()


init_sound()


def play_event(ev):
    if profile["volume"] > 0 and ev in SND:
        try:
            SND[ev].play()
        except Exception:
            pass


# ---------- фигуры ----------
def render_piece(piece, size, theme="classic"):
    col, t = piece
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    S = size * 0.9
    cx = cy = size / 2.0
    fill, edge, det = PIECE_THEMES[theme][col]
    ow = max(2, int(size * 0.03))

    def P(pt):
        return (int(cx + pt[0] * S), int(cy + pt[1] * S))

    shapes = SHAPES[t]
    for kind, data in shapes:          # сначала обводка
        if kind == "poly":
            pts = [P(p) for p in data]
            pygame.draw.polygon(surf, edge, pts)
            pygame.draw.polygon(surf, edge, pts, ow * 2)
        else:
            x, y, rad = data
            pygame.draw.circle(surf, edge, P((x, y)), int(rad * S) + ow)
    for kind, data in shapes:          # затем заливка
        if kind == "poly":
            pygame.draw.polygon(surf, fill, [P(p) for p in data])
        else:
            x, y, rad = data
            pygame.draw.circle(surf, fill, P((x, y)), int(rad * S))
    lw = max(2, int(size * 0.025))
    for item in DETAILS.get(t, []):    # детали
        if item[0] == "line":
            pygame.draw.line(surf, det, P(item[1]), P(item[2]), lw)
        else:
            x, y, rad = item[1]
            pygame.draw.circle(surf, det, P((x, y)), max(2, int(rad * S)))
    return surf


# --- темы фигур и досок ---
# для каждой стороны: (заливка, контур, детали)
PIECE_THEMES = {
    "classic": {"w": ((250, 250, 250), (15, 15, 15), (15, 15, 15)),
                "b": ((60, 60, 68), (228, 228, 232), (240, 240, 240))},
    "colorful": {"w": ((220, 40, 45), (250, 250, 250), (250, 250, 250)),
                 "b": ((35, 95, 225), (250, 250, 250), (250, 250, 250))},
    "wooden": {"w": ((243, 233, 215), (82, 52, 28), (120, 80, 46)),
               "b": ((98, 62, 38), (232, 214, 186), (225, 200, 165))},
    "_king": {"w": ((200, 205, 225), (255, 255, 255), (255, 255, 255)),
              "b": ((200, 205, 225), (255, 255, 255), (255, 255, 255))},
}
_piece_cache = {}


def get_pieces(theme):
    if theme not in _piece_cache:
        _piece_cache[theme] = {c + t: render_piece(c + t, cell, theme)
                               for c in "wb" for t in "PNBRQK"}
    return _piece_cache[theme]


def set_piece_theme(name):
    global PIECES
    PIECES = get_pieces(name)


PIECES = get_pieces(profile["pieces"])

# доски: (светлая клетка, тёмная клетка, цвет точек ходов, цвет выбранной клетки)
BOARD_THEMES = {
    "classic": ((236, 236, 238), (66, 66, 72), (40, 150, 70), (80, 200, 80)),
    "grass": ((126, 184, 92), (44, 98, 54), (250, 240, 120), (255, 255, 255)),
    "colorful": ((145, 26, 32), (28, 28, 32), (120, 220, 255), (70, 190, 255)),   # красный темнее: шах и мат заметнее
    "wooden": ((246, 238, 226), (192, 148, 104), (60, 140, 60), (90, 200, 90)),
    "sea": ((238, 244, 250), (22, 56, 112), (255, 190, 40), (255, 200, 60)),     # синий темнее: пат заметнее
}
DOT_COLOR = (40, 150, 70)
SEL_COLOR = (80, 200, 80)


def apply_board_theme(name):
    global LIGHT, DARK, DOT_COLOR, SEL_COLOR
    LIGHT, DARK, DOT_COLOR, SEL_COLOR = BOARD_THEMES[name]
    _label_cache.clear()


def draw_star(cx, cy, R, color=GOLD):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rad = R if i % 2 == 0 else R * 0.42
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    pygame.draw.polygon(screen, color, pts)


# ---------- состояние ----------
game = Game()
selected = None
moves = []
scene = "intro" if INTRO_ENABLED else "menu"
settings_back = "menu"
play_mode = "bot"   # "bot" или "pvp" (для экрана выбора цвета)
pending_level = None
bot_level = None    # None - игра вдвоём, 1..5 - бот (число звёзд)
human = "w"         # за какую сторону играет человек
flip = False        # доска перевёрнута (чёрные снизу)
rated_game = False
rated_settled = False
rated_delta = 0
bot_job = None
thinking = False
moves_scroll = 0
dragging_slider = False
toast_text = ""
toast_until = 0.0
nick_buf = ""
kb_layout = "en"
kb_shift = True
rv_idx = 0
review_job = None


def to_screen(r, c):
    """Координаты доски <-> экрана (если flip, доска перевёрнута)."""
    if flip:
        return 7 - r, 7 - c
    return r, c


def toast(msg, secs=2.2):
    global toast_text, toast_until
    toast_text = msg
    toast_until = time.time() + secs


def nick_text():
    return profile["nick"] or T("Игрок", "Player")


# ---------- сохранение партии ----------
def save_exists():
    return os.path.exists(SAVE_FILE)


def save_game():
    try:
        data = {
            "level": bot_level,
            "human": human,
            "flip": flip,
            "coach": coach_game,
            "moves": [m[:5] for m in game.log if m[5] is not None],
        }
        with open(SAVE_FILE, "w") as f:
            json.dump(data, f)
        toast(T("Партия сохранена", "Game saved"))
    except Exception:
        toast(T("Не удалось сохранить", "Could not save"))


def load_game():
    global scene, stats_done
    try:
        with open(SAVE_FILE) as f:
            data = json.load(f)
        lvl = data["level"]
        if lvl:
            start_game(lvl, data["human"], coach=bool(data.get("coach")))
        else:
            start_game(None, "b" if data.get("flip") else "w")
        for r, c, r2, c2, pr in data["moves"]:
            game.move(r, c, r2, c2)
            if game.promo:
                game.choose_promo(pr or "Q")
        game.sound_queue = []
        game.check_started = None
        stats_done = bool(game.over)         # уже оконченную партию заново не считаем
    except Exception:
        game.reset()
        go_menu()
        toast(T("Не удалось загрузить", "Could not load"))


# ---------- раскладка кнопок ----------
def layout_buttons(n, extra=0):
    mw = min(int(W * 0.88), cell * 7)
    mh = int(cell * 0.85)
    gap = int(cell * 0.25)
    total = n * mh + (n - 1) * gap
    limit = int(H * 0.78) - extra
    if total > limit:                       # длинное меню: уменьшаем кнопки, чтобы всё поместилось
        k = limit / float(total)
        mh = max(int(cell * 0.5), int(mh * k))
        gap = max(4, int(gap * k))
        total = n * mh + (n - 1) * gap
    y0 = (H - total) // 2 + int(cell * 0.4) + extra
    rects = [pygame.Rect((W - mw) // 2, y0 + i * (mh + gap), mw, mh) for i in range(n)]
    return rects, y0


def build_buttons(items, extra=0):
    rects, y0 = layout_buttons(len(items), extra)
    return [(k, ru, en, s, r) for (k, ru, en, s), r in zip(items, rects)], y0


MW = min(int(W * 0.88), cell * 7)

main_buttons = []
main_y0 = 0
pill_rect = pygame.Rect(0, 0, 10, 10)


def build_main():
    global main_buttons, main_y0, pill_rect, king_main_size
    items = []
    if save_exists():
        items.append(("load", "Продолжить партию", "Continue game", 0))
    items += [("play", "Играть", "Play", 0),
              ("challenges", "Испытания", "Challenges", 0),
              ("cosmetics", "Косметика", "Cosmetics", 0),
              ("settings", "Настройки", "Settings", 0)]
    main_buttons, main_y0 = build_buttons(items, extra=int(cell * 0.7))
    pill_rect = pygame.Rect((W - MW) // 2, main_y0 - int(cell * 1.2), MW, int(cell * 0.7))
    king_main_size = max(120, min(int(W * 0.85), pill_rect.top - 32))


build_main()

play_buttons, play_y0 = build_buttons([
    ("bots", "Игра с ботами", "Play vs bot", 0),
    ("coach", "Игра с тренером", "Play with a coach", 0),
    ("pvp", "Игра вживую", "Two players", 0),
    ("rated", "Рейтинговая игра", "Rated game", -1),
    ("blitz", "Блиц", "Blitz", 0),
    ("rapid", "Рапид", "Rapid", 0),
    ("stars", "Игра со звёздами", "Games with stars", 0),
    ("back", "Назад", "Back", 0),
])

bot_buttons, bot_y0 = build_buttons([
    (1, "Бот: лёгкий", "Bot: easy", 1),
    (2, "Бот: средний", "Bot: medium", 2),
    (3, "Бот: сложный", "Bot: hard", 3),
    (4, "Бот: эксперт", "Bot: expert", 4),
    (5, "Бот: мастер", "Bot: master", 5),
    (6, "Гроссмейстер", "Grandmaster", 6),
    ("back", "Назад", "Back", 0),
])

color_buttons, color_y0 = build_buttons([
    ("w", "Белыми", "White", 0),
    ("b", "Чёрными", "Black", 0),
    ("r", "Случайно", "Random", 0),
    ("back", "Назад", "Back", 0),
])

confirm_buttons, confirm_y0 = build_buttons([
    ("yes", "Да, сдаться", "Yes, resign", 0),
    ("no", "Нет", "No", 0),
])


def pause_buttons():
    if rated_game:
        items = [("resume", "Продолжить", "Resume", 0),
                 ("settings", "Настройки", "Settings", 0)]
        if rated_settled:
            items.append(("menu", "В главное меню", "Main menu", 0))
    else:
        items = [("resume", "Продолжить", "Resume", 0),
                 ("save", "Сохранить партию", "Save game", 0),
                 ("settings", "Настройки", "Settings", 0),
                 ("restart", "Заново", "Restart", 0),
                 ("menu", "В главное меню", "Main menu", 0)]
    return build_buttons(items)[0]


# --- кнопки в игре ---
gb_w = min(int(cell * 2.7), (W - 40) // 3)
gb_h = max(40, int(cell * 0.8))
gb_gap = 10
gb_total = 3 * gb_w + 2 * gb_gap
gb_x = (W - gb_total) // 2
gb_y = oy + 8 * cell + max(10, (H - oy - 8 * cell - gb_h) // 2)
btn_menu = pygame.Rect(gb_x, gb_y, gb_w, gb_h)
btn_moves = pygame.Rect(gb_x + gb_w + gb_gap, gb_y, gb_w, gb_h)
btn_third = pygame.Rect(gb_x + 2 * (gb_w + gb_gap), gb_y, gb_w, gb_h)
_bw = min(cell * 2, (W - 40) // 2)
btn_back = pygame.Rect(W // 2 - _bw, H - gb_h - 15, 2 * _bw, gb_h)
_rw = (W - 20 - 4 * 10) // 5
rv_buttons = [(k, pygame.Rect(10 + i * (_rw + 10), gb_y, _rw, gb_h))
              for i, k in enumerate(["first", "prev", "next", "last", "back"])]

# --- меню превращения пешки ---
pw = int(cell * 1.4)
promo_rects = {}
for _i, _t in enumerate("QRBN"):
    _x = W // 2 - 2 * pw - 15 + _i * (pw + 10)
    promo_rects[_t] = pygame.Rect(_x, H // 2 - pw // 2, pw, pw)

# --- настройки ---
sl_x0 = int(W * 0.12)
sl_x1 = int(W * 0.88)
sl_y = int(cell * 3.0)
slider_hit = pygame.Rect(sl_x0 - 30, sl_y - int(cell * 0.45), sl_x1 - sl_x0 + 60, int(cell * 0.9))
_lw = (MW - 20) // 2
lang_ru_rect = pygame.Rect((W - MW) // 2, int(cell * 5.5), _lw, int(cell * 0.85))
lang_en_rect = pygame.Rect((W - MW) // 2 + _lw + 20, int(cell * 5.5), _lw, int(cell * 0.85))

# --- ввод ника ---
nick_cancel = pygame.Rect(15, 12, int(cell * 2.2), int(cell * 0.7))
nick_ok = pygame.Rect(W - 15 - int(cell * 2.2), 12, int(cell * 2.2), int(cell * 0.7))
nick_field = pygame.Rect((W - MW) // 2, int(cell * 1.3), MW, int(cell * 0.9))
kb_top = int(cell * 2.7)
KB_EN = ["1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"]
KB_RU = ["1234567890", "йцукенгшщзхъ", "фывапролджэ", "ячсмитьбю"]


def kb_keys():
    rows = KB_RU if kb_layout == "ru" else KB_EN
    nrows = len(rows) + 1
    kh = min(int(cell * 0.95), (H - kb_top - 15) // nrows - 8)
    kw = min((W - 20) // 12 - 6, int(cell * 1.25))
    keys = []
    y = kb_top
    for row in rows:
        total = len(row) * (kw + 6) - 6
        x = (W - total) // 2
        for ch in row:
            label = ch.upper() if (kb_shift and ch.isalpha()) else ch
            keys.append((pygame.Rect(x, y, kw, kh), label, ("char", label)))
            x += kw + 6
        y += kh + 8
    specs = []
    if RU_AVAILABLE:
        specs.append((int(kw * 1.6), "EN" if kb_layout == "ru" else "RU", ("lang", None)))
    specs.append((int(kw * 1.6), "Aa", ("shift", None)))
    specs.append((kw * 4, T("пробел", "space"), ("space", None)))
    specs.append((int(kw * 1.6), "<-", ("back", None)))
    total = sum(s[0] for s in specs) + 6 * (len(specs) - 1)
    x = (W - total) // 2
    for width, label, action in specs:
        keys.append((pygame.Rect(x, y, width, kh), label, action))
        x += width + 6
    return keys


_label_cache = {}
apply_board_theme(profile["board"])


def board_label(text, on_light):
    key = (text, on_light)
    if key not in _label_cache:
        _label_cache[key] = font_small.render(text, True, DARK if on_light else LIGHT)
    return _label_cache[key]


# ---------- примитивы рисования ----------
# ---------- нажатие кнопок: объём, «вдавливание», тихий звук ----------
PRESS_MIN = 0.12                # сколько секунд кнопка остаётся вдавленной минимум
btn_registry = []               # прямоугольники кнопок, нарисованных в этом кадре
press = {"rect": None, "t": 0.0, "held": False}


def darken(c, f):
    return (int(c[0] * f), int(c[1] * f), int(c[2] * f))


def lighten(c, f):
    return (min(255, int(c[0] * f)), min(255, int(c[1] * f)), min(255, int(c[2] * f)))


def button_face(rect, radius=12, color=BTN):
    """Рисует кнопку с объёмом. Нажатая кнопка опускается и темнеет.
    Возвращает прямоугольник лицевой части (для текста)."""
    btn_registry.append(rect)
    pressed = (press["rect"] is not None and press["rect"] == rect
               and (press["held"] or time.time() - press["t"] < PRESS_MIN))
    depth = max(3, int(rect.height * 0.07))
    if pressed:
        face = rect.move(0, depth)
        pygame.draw.rect(screen, darken(color, 0.78), face, border_radius=radius)
    else:
        pygame.draw.rect(screen, darken(color, 0.5), rect.move(0, depth), border_radius=radius)
        face = rect
        pygame.draw.rect(screen, color, face, border_radius=radius)
        pygame.draw.line(screen, lighten(color, 1.35),
                         (face.x + radius, face.y + 2), (face.right - radius, face.y + 2), 2)
    return face


def draw_button(rect, text):
    face = button_face(rect, 12)
    img = font_text.render(text, True, WHITE)
    screen.blit(img, img.get_rect(center=face.center))


def draw_menu_button(rect, label, stars, sub=None):
    rect = button_face(rect, 16)
    img = font_text.render(label, True, WHITE)
    if sub:                                   # мелкий текст под названием (например, «на рейтинг»)
        simg = font_small.render(sub, True, (200, 200, 205))
        y = rect.centery - (img.get_height() + simg.get_height()) // 2
        screen.blit(img, (rect.centerx - img.get_width() // 2, y))
        screen.blit(simg, (rect.centerx - simg.get_width() // 2, y + img.get_height()))
        return
    R = int(rect.height * 0.22)
    sp = int(R * 2.4)
    total = img.get_width() + (int(R * 1.2) + stars * sp if stars else 0)
    x = rect.centerx - total // 2
    screen.blit(img, (x, rect.centery - img.get_height() // 2))
    for i in range(stars):
        draw_star(x + img.get_width() + int(R * 1.2) + i * sp + R, rect.centery, R)


def draw_button_list(buttons):
    for key, ru, en, stars, rect in buttons:
        n = stars_for_elo(profile["elo"]) if stars == -1 else stars
        sub = BTN_SUB.get(key)
        draw_menu_button(rect, T(ru, en), n, T(sub[0], sub[1]) if sub else None)


def hit_button(buttons, pos):
    for item in buttons:
        if item[-1].collidepoint(pos):
            return item[0]
    return None


def draw_title(text, y):
    img = font_title.render(text, True, TXT)
    screen.blit(img, img.get_rect(center=(W // 2, y)))


def tint_square(surface, x, y, color, alpha):
    surface.set_alpha(alpha)
    surface.fill(color)
    screen.blit(surface, (x, y))


def delta_text(d):
    return "0" if d == 0 else ("%+d" % d)


def status_text():
    if thinking:
        if star_game:
            sh = STAR_BOTS[star_game]["short"]
            return T("%s думает..." % sh[0], "%s is thinking..." % sh[1])
        return T("Бот думает...", "Bot is thinking...")
    if timeout_loser is not None and not game.over:
        if timeout_loser == human:
            s = T("Время вышло! Вы проиграли", "Time is up! You lose")
        else:
            s = T("Время соперника вышло! Вы победили!", "Opponent's time is up! You win!")
        if rated_game and rated_settled and not no_elo():
            s += T("  Эло ", "  Elo ") + delta_text(rated_delta)
        return s
    if game.over:
        if game.mate:
            winner = opp(game.turn)
            if bot_level:
                if winner == human:
                    s = T("Мат! Вы победили!", "Checkmate! You win!")
                elif star_game:
                    sh = STAR_BOTS[star_game]["short"]
                    s = T("Мат! Победил " + sh[0], "Checkmate! " + sh[1] + " wins")
                else:
                    s = T("Мат! Победил бот", "Checkmate! Bot wins")
            else:
                who = T("белые", "White") if winner == "w" else T("чёрные", "Black")
                s = T("Мат! Победили " + who, "Checkmate! " + who + " wins")
        elif game.draw_reason == "repetition":
            s = T("Ничья: троекратное повторение", "Draw: threefold repetition")
        elif game.draw_reason == "fifty":
            s = T("Ничья: правило 50 ходов", "Draw: 50-move rule")
        elif game.draw_reason == "material":
            s = T("Ничья: мало фигур", "Draw: insufficient material")
        else:
            s = T("Пат — ничья", "Stalemate - draw")
        if rated_game and rated_settled and not no_elo():
            s += T("  Эло ", "  Elo ") + delta_text(rated_delta)
        return s
    if bot_level:
        s = T("Ваш ход", "Your move")
    else:
        who = T("белых", "White") if game.turn == "w" else T("чёрных", "Black")
        s = T("Ход " + who, who + " to move")
    if game.check:
        s += T(" — шах!", " - check!")
    return s


# ---------- отрисовка сцен ----------
def draw_main():
    draw_bg()
    ks = king_main_size
    ky = max(4, pill_rect.top - 24 - ks)         # король не заходит на кнопки
    screen.blit(get_king(ks, 80), (W // 2 - ks // 2, ky))
    draw_logo(ky + ks // 2)
    draw_menu_button(pill_rect, T("Изменить имя", "Change name"), 0)
    draw_button_list(main_buttons)
    draw_chip()


def draw_simple(buttons, y0, title_ru, title_en):
    draw_bg()
    draw_title(T(title_ru, title_en), y0 - int(cell * 0.9))
    draw_button_list(buttons)


def game_buttons():
    """Кнопки под доской: когда партия окончена, появляется «Разбор»."""
    n = 4 if (over_now() and game.log) else 3
    w = min(int(cell * 2.7), (W - 20 - 10 * (n - 1)) // n)
    total = n * w + 10 * (n - 1)
    x0 = (W - total) // 2
    keys = ["menu", "moves", "review", "third"] if n == 4 else ["menu", "moves", "third"]
    return {k: pygame.Rect(x0 + i * (w + 10), gb_y, w, gb_h) for i, k in enumerate(keys)}


def king_tints_game():
    kings = {"w": find_king(game.board, "w"), "b": find_king(game.board, "b")}
    tint = {}   # (r, c) -> (цвет, прозрачность)
    if game.mate:
        loser = game.turn
        tint[kings[loser]] = (RED, 200)
        tint[kings[opp(loser)]] = (GREEN, 200)
    elif (not game.has_moves) and (not game.check):      # пат: оба короля нежно-голубые
        tint[kings["w"]] = (SKY, 175)
        tint[kings["b"]] = (SKY, 175)
    elif game.check and game.check_started:
        k = 1.0 - (time.time() - game.check_started) / CHECK_FLASH
        if k > 0:
            tint[kings[game.turn]] = (RED, int(220 * k))
    return tint


def draw_badge(cx, cy, R, mark):
    color = MARKS[mark][1]
    pygame.draw.circle(screen, color, (cx, cy), R)
    pygame.draw.circle(screen, WHITE, (cx, cy), R, 2)
    if mark == "best":                      # белая звезда в зелёном кружке
        pygame.draw.polygon(screen, WHITE, star_pts(cx, cy + R * 0.05, R * 0.66))
    elif mark == "book":                    # белая книжка в коричневом кружке
        draw_book_icon(cx, cy, R)
    else:
        img = font_icon.render(MARKS[mark][0], True, (45, 35, 0) if mark == "inaccuracy" else WHITE)
        screen.blit(img, img.get_rect(center=(cx, cy)))


def draw_board(board, last, selected_sq, king_tint, dots, mark_info=None):
    """Доска с фигурами. mark_info = ((r, c), ключ метки) - значок в углу клетки.
    Если идёт анимация, фигуры плавно скользят, а взятая фигура исчезает с эффектом."""
    hl = pygame.Surface((cell, cell))
    el = anim_elapsed()
    moving = el is not None and el < anim["t_move"]
    hide = anim["hide"] if moving else ()
    for r in range(8):
        for c in range(8):
            sr, sc = to_screen(r, c)
            x, y = ox + sc * cell, oy + sr * cell
            light = (r + c) % 2 == 0
            pygame.draw.rect(screen, LIGHT if light else DARK, (x, y, cell, cell))
            if last and (r, c) in last:
                tint_square(hl, x, y, (255, 235, 90), 120)
            if selected_sq == (r, c):
                tint_square(hl, x, y, SEL_COLOR, 130)
            if (r, c) in king_tint:
                color, alpha = king_tint[(r, c)]
                tint_square(hl, x, y, color, alpha)
            if sc == 0:
                screen.blit(board_label(str(8 - r), light), (x + 3, y + 2))
            if sr == 7:
                img = board_label(FILES[c], light)
                screen.blit(img, (x + cell - img.get_width() - 3,
                                  y + cell - img.get_height() - 2))
            p = board[r][c]
            if p and (r, c) not in hide:
                screen.blit(PIECES[p], (x, y))
    if el is not None:
        if moving:
            e = smoothstep(el / anim["t_move"])
            if anim["cap"]:
                cp, (cr, cc) = anim["cap"]
                csr, csc = to_screen(cr, cc)
                screen.blit(PIECES[cp], (ox + csc * cell, oy + csr * cell))
            for piece, (fr, fc), (tr, tc) in anim["moves"]:
                sr1, sc1 = to_screen(fr, fc)
                sr2, sc2 = to_screen(tr, tc)
                screen.blit(PIECES[piece], (int(ox + (sc1 + (sc2 - sc1) * e) * cell),
                                            int(oy + (sr1 + (sr2 - sr1) * e) * cell)))
        elif anim["cap"] and anim["fx"] != "none":
            cp, (cr, cc) = anim["cap"]
            csr, csc = to_screen(cr, cc)
            k = (el - anim["t_move"]) / FX_TIME[anim["fx"]]
            mx, my = ox + csc * cell + cell // 2, oy + csr * cell + cell // 2
            if anim["fx"] == "shrink":                    # сжатие
                sz = max(2, int(cell * (1.0 - smoothstep(k))))
                img = pygame.transform.smoothscale(PIECES[cp], (sz, sz))
                img.set_alpha(int(255 * (1.0 - 0.5 * k)))
                screen.blit(img, (mx - sz // 2, my - sz // 2))
            else:                                         # леденцы и подарки
                draw_candy_burst(mx, my, k, PIECES[cp])
    for r, c in dots:
        sr, sc = to_screen(r, c)
        pygame.draw.circle(screen, DOT_COLOR,
                           (ox + sc * cell + cell // 2, oy + sr * cell + cell // 2),
                           cell // 7)
    if mark_info:
        for (r, c), mark in (mark_info if isinstance(mark_info, list) else [mark_info]):
            sr, sc = to_screen(r, c)
            R = int(cell * 0.21)
            draw_badge(ox + (sc + 1) * cell - R - 1, oy + sr * cell + R + 1, R, mark)


def draw_game():
    draw_bg()
    draw_board(game.board, game.last, selected, king_tints_game(), moves, coach_mark_info())
    draw_captures_game()
    draw_clocks()
    draw_coach()

    top_y = max(oy // 2, 20)
    img = font_text.render(status_text(), True, TXT)
    screen.blit(img, img.get_rect(center=(W // 2, top_y)))
    if star_game:           # имя соперника справа вверху
        nm = font_mid.render(T(STAR_BOTS[star_game]["short"][0], STAR_BOTS[star_game]["short"][1]), True, TXT)
        screen.blit(nm, (W - nm.get_width() - 14, top_y - nm.get_height() // 2))
    elif chal_game is not None:             # у испытаний сложность скрыта: только значок
        draw_chal_icon(CHAL_BOTS[chal_game]["key"], W - int(cell * 0.45), top_y, int(cell * 0.55))
    elif bot_level:           # звёзды сложности справа вверху
        R = max(8, int(cell * 0.17))
        sp = int(R * 2.4)
        x0 = W - 20 - R - (bot_level - 1) * sp
        for i in range(bot_level):
            draw_star(x0 + i * sp, top_y, R)

    btns = game_buttons()
    draw_button(btns["menu"], T("Меню", "Menu"))
    draw_button(btns["moves"], T("Ходы", "Moves"))
    if "review" in btns:
        draw_button(btns["review"], T("Разбор", "Review"))
    if rated_game:
        if rated_settled:
            draw_button(btns["third"], T("Выйти", "Exit"))
        else:
            draw_button(btns["third"], T("Сдаться", "Resign"))
    else:
        draw_button(btns["third"], T("Отмена", "Undo"))

    if game.promo:
        btn_registry.clear()
        shade = pygame.Surface((W, H))
        shade.set_alpha(160)
        shade.fill((0, 0, 0))
        screen.blit(shade, (0, 0))
        for t, rect in promo_rects.items():
            face = button_face(rect, 10, LIGHT)
            screen.blit(PIECES[game.turn + t],
                        (face.centerx - cell // 2, face.centery - cell // 2))


# ---------- разбор партии ----------
def open_review():
    global scene, rv_idx, review_job
    key = tuple(m[5] for m in game.log)
    if review_job is None or review_job["key"] != key:
        if review_job is not None:
            review_job["cancel"] = True
        positions = positions_from_game(game)
        mvs = [tuple(m[:5]) for m in game.log]
        n = len(mvs)
        final = None
        if game.mate:
            final = "mate"
        elif (not game.has_moves) and (not game.check):
            final = "stalemate"
        job = {"key": key, "positions": positions, "moves": mvs,
               "sans": [m[5] for m in game.log], "marks": [None] * n,
               "evals": [None] * (n + 1), "done": 0, "total": n + 1,
               "finished": False, "cancel": False, "error": False, "final": final}
        review_job = job
        threading.Thread(target=analyse_game, args=(positions, mvs, job), daemon=True).start()
    rv_idx = 0
    scene = "review"


def play_review_step(idx):
    job = review_job
    n = len(job["moves"])
    if idx == n and job["final"] == "mate":
        play_event("mate")
    elif idx == n and job["final"] == "stalemate":
        play_event("stalemate")
    elif idx >= 1:
        mv = job["moves"][idx - 1]
        prev = job["positions"][idx - 1].board
        piece = prev[mv[0]][mv[1]]
        cap = prev[mv[2]][mv[3]] is not None or bool(piece and piece[1] == "P" and mv[1] != mv[3])
        play_event("capture" if cap else "move")


def king_tints_review(job, idx):
    pos = job["positions"][idx]
    kings = {"w": find_king(pos.board, "w"), "b": find_king(pos.board, "b")}
    tint = {}
    if idx == len(job["moves"]) and job["final"] == "mate":
        loser = pos.turn
        tint[kings[loser]] = (RED, 200)
        tint[kings[opp(loser)]] = (GREEN, 200)
    elif idx == len(job["moves"]) and job["final"] == "stalemate":
        tint[kings["w"]] = (SKY, 175)
        tint[kings["b"]] = (SKY, 175)
    elif in_check(pos.board, pos.turn):
        tint[kings[pos.turn]] = (RED, 130)
    return tint


def review_title(job, idx):
    if idx == 0:
        return T("Начало партии", "Start position")
    k = idx - 1
    num = k // 2 + 1
    san = job["sans"][k]
    return ("%d. %s" % (num, san)) if k % 2 == 0 else ("%d... %s" % (num, san))


def eval_text(ev):
    if ev is None:
        return ""
    if ev > MATE - 200:
        return T("Оценка: мат белым", "Eval: mate for White")
    if ev < -MATE + 200:
        return T("Оценка: мат чёрным", "Eval: mate for Black")
    v = max(-15.0, min(15.0, ev / 100.0))
    return T("Оценка: ", "Eval: ") + ("%+.1f" % v)


def draw_arrow_button(rect, kind, disabled):
    rect = button_face(rect, 12)
    col = (120, 120, 120) if disabled else WHITE
    cx, cy = rect.center
    s = int(min(rect.height * 0.28, rect.width * 0.16))
    sign = -1 if kind in ("first", "prev") else 1
    bw = max(3, s // 3)

    def tri(x):         # треугольник, остриё направлено в сторону sign
        return [(x - sign * s, cy - s), (x + sign * s, cy), (x - sign * s, cy + s)]

    if kind in ("prev", "next"):
        pygame.draw.polygon(screen, col, tri(cx))
    elif kind == "last":
        pygame.draw.polygon(screen, col, tri(cx - s // 2))
        pygame.draw.rect(screen, col, (cx + s // 2 + 3, cy - s, bw, 2 * s))
    else:
        pygame.draw.polygon(screen, col, tri(cx + s // 2))
        pygame.draw.rect(screen, col, (cx - s // 2 - 3 - bw, cy - s, bw, 2 * s))


def draw_review():
    draw_bg()
    job = review_job
    n = len(job["moves"])
    pos = job["positions"][rv_idx]
    last = None
    mark_info = None
    info = None
    if rv_idx > 0:
        mv = job["moves"][rv_idx - 1]
        last = ((mv[0], mv[1]), (mv[2], mv[3]))
        info = job["marks"][rv_idx - 1]
        if info and info["mark"]:
            mark_info = ((mv[2], mv[3]), info["mark"])
    draw_board(pos.board, last, None, king_tints_review(job, rv_idx), [], mark_info)
    draw_captures(captured_from([p.board for p in job["positions"][:rv_idx]], job["moves"][:rv_idx]),
                  "b" if flip else "w")

    # первая строка: [значок] ход  название оценки
    y1 = max(int(oy * 0.32), 18)
    y2 = max(int(oy * 0.72), y1 + int(font_text.get_height() * 0.9))
    R = int(cell * 0.21)
    title = font_text.render(review_title(job, rv_idx), True, TXT)
    word = None
    if mark_info:
        name = T(MARKS[mark_info[1]][2], MARKS[mark_info[1]][3])
        wcol = MARKS[mark_info[1]][1] if TXT == WHITE else darken(MARKS[mark_info[1]][1], 0.7)
        word = font_text.render(name, True, wcol)
        if title.get_width() + word.get_width() + 2 * R + 40 > int(W * 0.96):
            word = font_mid.render(name, True, wcol)
    total = title.get_width() + ((2 * R + 12 + 14 + word.get_width()) if word else 0)
    x = W // 2 - total // 2
    if word:
        draw_badge(x + R, y1, R, mark_info[1])
        x += 2 * R + 12
    screen.blit(title, (x, y1 - title.get_height() // 2))
    if word:
        screen.blit(word, (x + title.get_width() + 14, y1 - word.get_height() // 2))

    # вторая строка: оценка позиции и подсказка (фигура и куда было лучше сходить)
    ev = eval_text(job["evals"][rv_idx])
    seq = []
    if ev:
        seq.append(("text", font_mid.render(ev, True, TXT_SUB)))
    hint = info.get("hint") if info else None
    if hint and info["mark"] in ("inaccuracy", "mistake", "blunder"):
        mover = job["positions"][rv_idx - 1].turn
        if seq:
            seq.append(("gap", int(cell * 0.3)))
        seq += hint_items(hint, mover)
        label = ("text", font_mid.render(T("лучший ход", "best move"), True, TXT_DIM))
        if items_width(seq + [("gap", int(cell * 0.12)), label]) <= int(W * 0.96):
            seq += [("gap", int(cell * 0.12)), label]
        while len(seq) > 2 and items_width(seq) > int(W * 0.96) and seq[0][0] == "text":
            seq = seq[2:]                    # не помещается - убираем оценку
    if seq:
        draw_items(seq, W // 2, y2)
    if not job["finished"]:
        img = font_small.render(T("Анализ: ", "Analysis: ") + "%d/%d" % (job["done"], job["total"]),
                                True, TXT_DIM)
        screen.blit(img, (W - img.get_width() - 12, 6))

    for key, rect in rv_buttons:
        if key == "back":
            draw_button(rect, T("Назад", "Back"))
        else:
            disabled = (key in ("first", "prev") and rv_idx == 0) or \
                       (key in ("next", "last") and rv_idx == n)
            draw_arrow_button(rect, key, disabled)


# ---------- фоны (рисуются кодом) ----------
def lerp(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


def glow(layer, cx, cy, r, color, steps=12, max_alpha=60):
    """Мягкое свечение: круги с растущей к центру непрозрачностью."""
    for i in range(steps, 0, -1):
        a = int(max_alpha * (1.0 - (i - 1) / float(steps)))
        pygame.draw.circle(layer, (color[0], color[1], color[2], a),
                           (int(cx), int(cy)), max(1, int(r * i / float(steps))))


def draw_sphere(surf, cx, cy, r, dark, light, steps=14):
    """Шар с объёмом: вложенные круги, сдвинутые к источнику света."""
    for i in range(steps):
        k = i / float(steps - 1)
        rad = max(1, int(r * (1 - 0.78 * k)))
        pygame.draw.circle(surf, lerp(dark, light, k),
                           (int(cx - r * 0.28 * k), int(cy - r * 0.28 * k)), rad)


def render_bg_classic(w, h):
    s = pygame.Surface((w, h))
    top, bot = (72, 74, 80), (42, 44, 48)
    for y in range(h):
        pygame.draw.line(s, lerp(top, bot, y / float(max(1, h - 1))), (0, y), (w, y))
    return s


def render_bg_space(w, h):
    s = pygame.Surface((w, h))
    s.fill((4, 4, 12))
    m = min(w, h)
    layer = pygame.Surface((w, h), pygame.SRCALPHA)
    glow(layer, w * 0.25, h * 0.18, m * 0.7, (90, 50, 160), 12, 46)
    glow(layer, w * 0.85, h * 0.62, m * 0.8, (30, 90, 170), 12, 42)
    glow(layer, w * 0.40, h * 0.95, m * 0.6, (150, 40, 90), 12, 34)
    s.blit(layer, (0, 0))
    rng = random.Random(42)
    for _ in range(int(w * h / 4500)):
        x = rng.randrange(w)
        y = rng.randrange(h)
        b = rng.choice((110, 150, 190, 235, 255))
        pygame.draw.circle(s, (b, b, min(255, b + 25)), (x, y), 2 if rng.random() < 0.08 else 1)
    # планета с кольцом
    cx, cy, r = int(w * 0.27), int(h * 0.20), max(6, int(m * 0.15))
    ring = pygame.Rect(cx - int(r * 1.7), cy - int(r * 0.36), int(r * 3.4), int(r * 0.72))
    rw = max(2, int(r * 0.09))
    pygame.draw.ellipse(s, (150, 125, 90), ring, rw)
    draw_sphere(s, cx, cy, r, (110, 70, 35), (245, 200, 130))
    pygame.draw.arc(s, (225, 200, 150), ring, math.pi, 2 * math.pi, rw)
    # голубая планета
    draw_sphere(s, int(w * 0.78), int(h * 0.52), max(6, int(m * 0.20)), (10, 30, 90), (100, 175, 255))
    # красная планета и маленькая серая
    draw_sphere(s, int(w * 0.22), int(h * 0.80), max(4, int(m * 0.08)), (90, 20, 20), (240, 115, 85))
    draw_sphere(s, int(w * 0.86), int(h * 0.12), max(3, int(m * 0.035)), (70, 70, 80), (200, 200, 210))
    return s


def dune_y(w, h, x, layer):
    base = (0.70, 0.78, 0.88)[layer] * h
    amp = (0.022, 0.028, 0.034)[layer] * h
    return base + amp * math.sin(x / float(w) * (2.2 + 0.9 * layer) * 2 * math.pi + layer * 1.7)


def render_bg_desert(w, h):
    s = pygame.Surface((w, h))
    horizon = max(2, int(h * 0.76))
    top, bot = (36, 112, 205), (252, 222, 160)
    for y in range(horizon):
        pygame.draw.line(s, lerp(top, bot, (y / float(horizon)) ** 1.4), (0, y), (w, y))
    # палящее солнце у верхнего угла
    sx, sy = int(w * 0.80), int(h * 0.12)
    sr = max(6, int(min(w, h * 0.5) * 0.075))
    layer = pygame.Surface((w, h), pygame.SRCALPHA)
    glow(layer, sx, sy, sr * 3.4, (255, 220, 120), 14, 70)
    s.blit(layer, (0, 0))
    for i in range(16):
        ang = i * math.pi / 8 + 0.2
        r1 = sr * 1.25
        r2 = sr * (2.1 if i % 2 == 0 else 1.7)
        d = 0.07
        pts = [(sx + math.cos(ang - d) * r1, sy + math.sin(ang - d) * r1),
               (sx + math.cos(ang) * r2, sy + math.sin(ang) * r2),
               (sx + math.cos(ang + d) * r1, sy + math.sin(ang + d) * r1)]
        pygame.draw.polygon(s, (255, 240, 170), [(int(a), int(b)) for a, b in pts])
    pygame.draw.circle(s, (255, 214, 90), (sx, sy), sr + 3)
    pygame.draw.circle(s, (255, 247, 205), (sx, sy), sr)
    # песчаные дюны
    sand = [(230, 192, 124), (214, 170, 96), (192, 146, 76)]
    step = max(2, w // 120)
    for li in range(3):
        pts = [(0, h)]
        for x in range(0, w + step, step):
            pts.append((x, int(dune_y(w, h, x, li))))
        pts.append((w, h))
        pygame.draw.polygon(s, sand[li], pts)
    return s


def draw_camel(target, x, ground_y, u, step, color=(62, 40, 24)):
    """Силуэт верблюда (вид сбоку, идёт вправо). x - середина тела, u - условная единица."""
    def P(dx, dy):
        return (int(x + dx * u), int(ground_y + dy * u))
    leg_w = max(2, int(u * 0.38))
    for dx, ph in ((-1.7, 0.0), (-1.0, math.pi), (1.0, 0.0), (1.7, math.pi)):
        sw = math.sin(step + ph) * 0.55
        pygame.draw.line(target, color, P(dx, -2.7), P(dx + sw, 0.0), leg_w)
    bx, by = P(-2.4, -4.2)
    pygame.draw.ellipse(target, color, pygame.Rect(bx, by, max(2, int(4.8 * u)), max(2, int(1.9 * u))))
    pygame.draw.circle(target, color, P(-0.8, -4.4), max(2, int(0.8 * u)))
    pygame.draw.circle(target, color, P(0.7, -4.3), max(2, int(0.75 * u)))
    pygame.draw.polygon(target, color, [P(1.6, -3.8), P(2.5, -6.2), P(3.0, -6.0), P(2.3, -3.3)])
    pygame.draw.polygon(target, color, [P(2.5, -6.4), P(4.0, -6.1), P(3.9, -5.6), P(2.7, -5.7)])
    pygame.draw.line(target, color, P(-2.3, -3.6), P(-2.8, -2.4), max(1, int(u * 0.25)))


def draw_caravan(target, w, h, t):
    """Три верблюда медленно идут по гребню дюны."""
    span = w * 1.6
    for i in range(3):
        x = (i * w * 0.24 + t * w * 0.02) % span - w * 0.3
        u = w * 0.024 * (1.0 - 0.06 * i)
        draw_camel(target, x, dune_y(w, h, x, 1) + h * 0.006, u, t * 3.2 + i * 0.9)


_bg_cache = {}


def get_bg(kind, w, h):
    key = (kind, w, h)
    if key not in _bg_cache:
        fn = {"classic": render_bg_classic, "space": render_bg_space, "desert": render_bg_desert,
              "white": render_bg_white, "stickers": render_bg_stickers,
              "newyear": render_bg_newyear}[kind]
        _bg_cache[key] = fn(w, h).convert()
    return _bg_cache[key]


GAME_SCENES = ("game", "pause", "moves", "review", "confirm")


def bg_visible():
    show = profile["bgshow"]
    in_game = scene in GAME_SCENES
    if show == "all":
        return True
    if show == "game":
        return in_game
    return not in_game


def draw_bg():
    """Фон экрана: выбранная тема там, где разрешено, иначе обычный серый."""
    kind = profile["bg"] if bg_visible() else "classic"
    set_text_colors(kind == "white")
    screen.blit(get_bg(kind, W, H), (0, 0))
    if kind == "desert":
        draw_caravan(screen, W, H, time.time())


# ---------- большой король (за названием) ----------
_king_cache = {}


def get_king(size, alpha):
    key = (size, alpha)
    if key not in _king_cache:
        base = render_piece("wK", size, "_king")
        base.set_alpha(alpha)
        hat = pygame.Surface((size, size), pygame.SRCALPHA)
        decorate_king(hat, size, False)                # новогодний колпак: ярче «призрачного» короля
        hat.set_alpha(min(255, int(alpha * 2.4) + 30))
        res = pygame.Surface((size, size), pygame.SRCALPHA)
        res.blit(base, (0, 0))
        res.blit(hat, (0, 0))
        _king_cache[key] = res
    return _king_cache[key]


_logo_cache = {}


def candy_letter(ch, font):
    """Буква-леденец: красно-белые диагональные полосы внутри буквы, тёмная окантовка."""
    glyph = font.render(ch, True, (255, 255, 255))
    w, h = glyph.get_size()
    o = max(2, h // 26)
    stripes = pygame.Surface((w, h), pygame.SRCALPHA)
    stripes.fill((248, 248, 248, 255))
    sw = max(5, h // 7)
    for i in range(-h, w + h, sw * 2):
        pygame.draw.polygon(stripes, (214, 32, 50, 255), [(i, h), (i + sw, h), (i + sw + h, 0), (i + h, 0)])
    stripes.blit(glyph, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    out = pygame.Surface((w + 2 * o, h + 2 * o), pygame.SRCALPHA)
    dark = font.render(ch, True, (96, 14, 26))
    for dx in (-o, 0, o):
        for dy in (-o, 0, o):
            if dx or dy:
                out.blit(dark, (o + dx, o + dy))
    out.blit(stripes, (o, o))
    return out


def logo_images(col, shadow):
    """Название «Chess Master»: последняя буква R - новогодний леденец."""
    key = (col, shadow)
    if key not in _logo_cache:
        left = font_logo.render("Chess Maste", True, col)
        left_sh = font_logo.render("Chess Maste", True, shadow)
        candy = candy_letter("R", font_logo)
        r_sh = font_logo.render("R", True, shadow)
        o = (candy.get_width() - r_sh.get_width()) // 2
        w = left.get_width() + candy.get_width() - 2 * o
        h = max(left.get_height(), candy.get_height())
        img = pygame.Surface((w, h), pygame.SRCALPHA)
        sh = pygame.Surface((w, h), pygame.SRCALPHA)
        img.blit(left, (0, (h - left.get_height()) // 2))
        img.blit(candy, (left.get_width() - o, (h - candy.get_height()) // 2))
        sh.blit(left_sh, (0, (h - left.get_height()) // 2))
        sh.blit(r_sh, (left.get_width(), (h - r_sh.get_height()) // 2))
        _logo_cache[key] = (img, sh)
    return _logo_cache[key]


def draw_logo(cy, force_white=False):
    col = WHITE if (force_white or TXT == WHITE) else TXT
    shadow = (0, 0, 0) if col == WHITE else (255, 255, 255)
    img, sh = logo_images(col, shadow)
    maxw = int(W * 0.94)
    if img.get_width() > maxw:
        k = maxw / float(img.get_width())
        size = (maxw, max(1, int(img.get_height() * k)))
        img = pygame.transform.smoothscale(img, size)
        sh = pygame.transform.smoothscale(sh, size)
    o = max(2, int(cell * 0.03))
    screen.blit(sh, sh.get_rect(center=(W // 2 + o, cy + o)))
    screen.blit(img, img.get_rect(center=(W // 2, cy)))


# ---------- косметика ----------
COS_BOARD_KEYS = list(BOARD_KEYS)
COS_PIECE_KEYS = list(PIECE_KEYS)
COS_BG_KEYS = list(BG_KEYS)
VIS_ITEMS = [("game", "Во время игры", "During the game"),
             ("menus", "Только в меню", "Menus only"),
             ("all", "Везде", "Everywhere")]

cos_buttons, cos_y0 = build_buttons([
    ("boards", "Доски", "Boards", 0),
    ("pieces", "Фигуры", "Pieces", 0),
    ("bg", "Фон", "Background", 0),
    ("avatars", "Аватар", "Avatar", 0),
    ("fx", "Эффекты", "Effects", 0),
    ("vis", "Визуализация", "Visibility", 0),
    ("back", "Назад", "Back", 0),
])
vis_buttons, vis_y0 = build_buttons([(k, ru, en, 0) for k, ru, en in VIS_ITEMS]
                                    + [("back", "Назад", "Back", 0)])


def tile_rects(n, aspect, max_h_frac=0.42):
    gap = int(cell * 0.3)
    tw = (W - (n + 1) * gap) // n
    th = int(tw * aspect)
    limit = int(H * max_h_frac)
    if th > limit:
        th = limit
        tw = int(th / aspect)
    total = n * tw + (n - 1) * gap
    x0 = (W - total) // 2
    y = H // 2 - th // 2
    return [pygame.Rect(x0 + i * (tw + gap), y, tw, th) for i in range(n)]


def grid_rects(n, cols, aspect):
    """Плитки сеткой (последний ряд по центру)."""
    gap = int(cell * 0.25)
    top = int(cell * 1.6)
    bottom = btn_back.top - int(cell * 0.3)
    area_h = bottom - top
    rows = (n + cols - 1) // cols
    tw_w = (W - (cols + 1) * gap) // cols
    th_h = (area_h - (rows - 1) * gap) // rows
    th = max(20, min(int(tw_w * aspect), th_h))
    tw = max(20, int(th / aspect))
    y0 = top + (area_h - (rows * th + (rows - 1) * gap)) // 2
    out = []
    for i in range(n):
        r, c = divmod(i, cols)
        in_row = min(cols, n - r * cols)
        x0 = (W - (in_row * tw + (in_row - 1) * gap)) // 2
        out.append(pygame.Rect(x0 + c * (tw + gap), y0 + r * (th + gap), tw, th))
    return out


TILES = {"boards": grid_rects(len(BOARD_KEYS), 3, 1.0),
         "pieces": grid_rects(len(PIECE_KEYS), 2, 0.5),
         "bg": grid_rects(len(BG_KEYS), 3, min(H / float(W), 1.4)),
         "avatars": grid_rects(len(AVATAR_KEYS), 6, 1.0)}

_scaled = {}


def scaled_piece(theme, name, size):
    k = (theme, name, size)
    if k not in _scaled:
        _scaled[k] = pygame.transform.smoothscale(get_pieces(theme)[name], (size, size))
    return _scaled[k]


def paint_board(inner, key):
    light, dark = BOARD_THEMES[key][0], BOARD_THEMES[key][1]
    sq = max(1, min(inner.w, inner.h) // 4)
    x0 = inner.centerx - 2 * sq
    y0 = inner.centery - 2 * sq
    for r in range(4):
        for c in range(4):
            pygame.draw.rect(screen, light if (r + c) % 2 == 0 else dark,
                             (x0 + c * sq, y0 + r * sq, sq, sq))


def paint_pieces(inner, key):
    sq = max(2, min(inner.h, inner.w // 2))
    x0 = inner.centerx - sq
    y0 = inner.centery - sq // 2
    pygame.draw.rect(screen, LIGHT, (x0, y0, sq, sq))
    pygame.draw.rect(screen, DARK, (x0 + sq, y0, sq, sq))
    screen.blit(scaled_piece(key, "wP", sq), (x0, y0))
    screen.blit(scaled_piece(key, "bP", sq), (x0 + sq, y0))


def paint_bg(inner, key):
    screen.blit(get_bg(key, inner.w, inner.h), inner.topleft)
    if key == "desert":
        draw_caravan(screen.subsurface(inner), inner.w, inner.h, time.time())


def draw_tile(rect, selected, painter, locked=False):
    face = button_face(rect, 14, (74, 74, 80))
    inner = face.inflate(-int(rect.w * 0.1), -int(rect.h * 0.1))
    painter(inner)
    if locked:                                        # недоступно: серое и с замочком
        gray_out(inner)
        draw_lock_icon(inner.centerx, inner.centery, min(inner.w, inner.h) * 0.45)
    if selected:
        pygame.draw.rect(screen, GOLD, face, 5, border_radius=14)
        R = int(cell * 0.2)
        cx, cy = face.right - R - 6, face.top + R + 6
        pygame.draw.circle(screen, GOLD, (cx, cy), R)
        pts = [(cx - int(R * 0.45), cy), (cx - int(R * 0.1), cy + int(R * 0.38)),
               (cx + int(R * 0.5), cy - int(R * 0.35))]
        pygame.draw.lines(screen, (30, 30, 30), False, pts, max(3, R // 4))


def draw_cos_tiles(title_ru, title_en, keys, rects, painter, current):
    draw_bg()
    draw_title(T(title_ru, title_en), int(cell * 0.9))
    kind = scene[4:]
    for k, r in zip(keys, rects):
        locked = is_locked(kind, k)
        draw_tile(r, k == current and not locked, lambda inner, kk=k: painter(inner, kk), locked)
    draw_button(btn_back, T("Назад", "Back"))


def draw_cos_vis():
    draw_bg()
    draw_title(T("Визуализация", "Visibility"), vis_y0 - int(cell * 1.1))
    sub = font_mid.render(T("Где показывать фон", "Where to show the background"),
                          True, TXT_SUB)
    screen.blit(sub, sub.get_rect(center=(W // 2, vis_y0 - int(cell * 0.45))))
    for key, ru, en, stars, rect in vis_buttons:
        if key == "back":
            draw_menu_button(rect, T(ru, en), 0)
            continue
        face = button_face(rect, 16)
        bs = int(face.height * 0.5)
        box = pygame.Rect(face.x + int(cell * 0.3), face.centery - bs // 2, bs, bs)
        pygame.draw.rect(screen, (30, 30, 34), box, border_radius=6)
        pygame.draw.rect(screen, WHITE, box, 3, border_radius=6)
        chosen = profile["bgshow"] == key
        if chosen:
            pts = [(box.x + int(bs * 0.2), box.y + int(bs * 0.55)),
                   (box.x + int(bs * 0.42), box.y + int(bs * 0.75)),
                   (box.x + int(bs * 0.82), box.y + int(bs * 0.25))]
            pygame.draw.lines(screen, GOLD, False, pts, max(3, bs // 6))
        img = font_text.render(T(ru, en), True, WHITE)
        screen.blit(img, (box.right + int(cell * 0.3), face.centery - img.get_height() // 2))
        if chosen:
            pygame.draw.rect(screen, GOLD, face, 3, border_radius=16)


def choose_board(k):
    profile["board"] = k
    apply_board_theme(k)
    save_profile()


def choose_pieces(k):
    profile["pieces"] = k
    set_piece_theme(k)
    save_profile()


def choose_bg(k):
    profile["bg"] = k
    save_profile()


def paint_avatar(inner, key):
    S = max(4, min(inner.w, inner.h))
    screen.blit(get_avatar(key, S), (inner.centerx - S // 2, inner.centery - S // 2))


def choose_avatar(k):
    profile["avatar"] = k
    save_profile()


def cos_click(pos):
    """Нажатия на экранах косметики и профиля. Возвращает True, если нажатие обработано."""
    global scene
    if scene == "profile":
        if btn_back.collidepoint(pos):
            go_menu()
        return True
    if scene == "cosmetics":
        key = hit_button(cos_buttons, pos)
        if key == "back":
            go_menu()
        elif key is not None:
            scene = "cos_" + key
        return True
    if scene in ("cos_boards", "cos_pieces", "cos_bg", "cos_avatars", "cos_fx"):
        name = scene[4:]
        keys = {"boards": COS_BOARD_KEYS, "pieces": COS_PIECE_KEYS, "bg": COS_BG_KEYS,
                "avatars": AVATAR_KEYS, "fx": COS_FX_KEYS}[name]
        pick = {"boards": choose_board, "pieces": choose_pieces, "bg": choose_bg,
                "avatars": choose_avatar, "fx": choose_fx}[name]
        for k, r in zip(keys, TILES[name]):
            if r.collidepoint(pos):
                if is_locked(name, k):
                    locked_msg["t0"] = time.time()      # красная надпись «пройдите испытание»
                else:
                    pick(k)
        if btn_back.collidepoint(pos):
            scene = "cosmetics"
        return True
    if scene == "cos_vis":
        key = hit_button(vis_buttons, pos)
        if key == "back":
            scene = "cosmetics"
        elif key is not None:
            profile["bgshow"] = key
            save_profile()
        return True
    return False


# ---------- заставка и экран загрузки ----------
scene_t0 = time.time()
intro_done = [False, False]


def spaced_text(text, font, color, gap):
    imgs = [font.render(ch, True, color) for ch in text]
    wd = sum(i.get_width() for i in imgs) + gap * (len(imgs) - 1)
    surf = pygame.Surface((wd, max(i.get_height() for i in imgs)), pygame.SRCALPHA)
    x = 0
    for i in imgs:
        surf.blit(i, (x, 0))
        x += i.get_width() + gap
    return surf


def draw_intro(t):
    screen.fill((0, 0, 0))
    a = intro_alpha(t)
    if a <= 0:
        return
    l1 = font_intro.render("negugldisk", True, (232, 232, 238))
    l2 = spaced_text("studio", font_intro_small, (190, 190, 200), max(2, int(cell * 0.12)))
    gap = int(cell * 0.12)
    bw = max(l1.get_width(), l2.get_width()) + 20
    block = pygame.Surface((bw, l1.get_height() + gap + l2.get_height()), pygame.SRCALPHA)
    block.blit(l1, ((bw - l1.get_width()) // 2, 0))
    block.blit(l2, ((bw - l2.get_width()) // 2, l1.get_height() + gap))
    block.set_alpha(int(255 * a))
    screen.blit(block, block.get_rect(center=(W // 2, H // 2)))


def draw_loading(t):
    screen.fill((0, 0, 0))
    ks = int(min(W * 0.9, H * 0.5))
    cy = int(H * 0.40)
    screen.blit(get_king(ks, 100), (W // 2 - ks // 2, cy - ks // 2))
    draw_logo(cy, True)
    track = pygame.Rect(int(W * 0.14), int(H * 0.80), int(W * 0.72), max(14, int(cell * 0.2)))
    pygame.draw.rect(screen, (48, 48, 54), track, border_radius=track.height // 2)
    p = loading_progress(t, LOADING_SECONDS)
    fw = int(track.width * p / 100.0)
    if fw >= track.height:
        pygame.draw.rect(screen, GOLD, (track.x, track.y, fw, track.height),
                         border_radius=track.height // 2)
    elif fw > 0:
        pygame.draw.rect(screen, GOLD, (track.x, track.y, fw, track.height))
    pygame.draw.rect(screen, (90, 90, 98), track, 2, border_radius=track.height // 2)
    img = font_mid.render("%d%%" % int(p), True, (200, 200, 208))
    screen.blit(img, img.get_rect(center=(W // 2, track.bottom + int(cell * 0.4))))
    if t < 0.9:                              # плавное появление из черного
        FADE_SURF.set_alpha(int(255 * (1 - smoothstep(t / 0.9))))
        screen.blit(FADE_SURF, (0, 0))


# ---------- плавные переходы ----------
FADE_OUT = 0.22
FADE_IN = 0.22
NO_FADE = {("game", "pause"), ("pause", "game"), ("game", "confirm"), ("confirm", "game")}
FADE_SURF = pygame.Surface((W, H))
FADE_SURF.fill((0, 0, 0))
trans = {"phase": None, "t0": 0.0, "snap": None, "d_out": FADE_OUT, "d_in": FADE_IN}


def start_fade(snap, d_out=FADE_OUT, d_in=FADE_IN):
    trans.update(phase="out", t0=time.time(), snap=snap, d_out=d_out, d_in=d_in)


def apply_transition():
    ph = trans["phase"]
    if ph is None:
        return
    now = time.time()
    el = now - trans["t0"]
    if ph == "out":
        screen.blit(trans["snap"], (0, 0))
        a = int(255 * smoothstep(el / trans["d_out"]))
        if el >= trans["d_out"]:
            trans.update(phase="in", t0=now, snap=None)
            a = 255
    else:
        a = int(255 * (1 - smoothstep(el / trans["d_in"])))
        if el >= trans["d_in"]:
            trans["phase"] = None
            a = 0
    if a > 0:
        FADE_SURF.set_alpha(a)
        screen.blit(FADE_SURF, (0, 0))


def draw_scene():
    btn_registry.clear()
    t = time.time() - scene_t0
    if scene == "intro":
        draw_intro(t)
    elif scene == "loading":
        draw_loading(t)
    elif scene == "menu":
        draw_main()
    elif scene == "play":
        draw_simple(play_buttons, play_y0, "Играть", "Play")
    elif scene == "bots":
        draw_simple(bot_buttons, bot_y0, "Выберите бота", "Choose a bot")
    elif scene == "color":
        draw_simple(color_buttons, color_y0, "Выберите цвет", "Choose color")
    elif scene == "cosmetics":
        draw_simple(cos_buttons, cos_y0, "Косметика", "Cosmetics")
    elif scene == "cos_boards":
        draw_cos_tiles("Доски", "Boards", COS_BOARD_KEYS, TILES["boards"], paint_board, profile["board"])
    elif scene == "cos_pieces":
        draw_cos_tiles("Фигуры", "Pieces", COS_PIECE_KEYS, TILES["pieces"], paint_pieces, profile["pieces"])
    elif scene == "cos_bg":
        draw_cos_tiles("Фон", "Background", COS_BG_KEYS, TILES["bg"], paint_bg, profile["bg"])
    elif scene == "cos_vis":
        draw_cos_vis()
    elif scene == "cos_avatars":
        draw_cos_tiles("Аватар", "Avatar", AVATAR_KEYS, TILES["avatars"], paint_avatar, profile["avatar"])
    elif scene == "profile":
        draw_profile()
    elif scene == "stars":
        draw_stars_menu()
    elif scene == "cos_fx":
        draw_cos_tiles("Эффекты", "Effects", COS_FX_KEYS, TILES["fx"], paint_fx, profile["effect"])
    elif scene == "challenges":
        draw_challenges()
    elif scene == "chal_newyear":
        draw_chal_newyear()
    elif scene == "game":
        draw_game()
    elif scene == "pause":
        draw_game()
        draw_pause()
    elif scene == "moves":
        draw_moves()
    elif scene == "settings":
        draw_settings()
    elif scene == "nick":
        draw_nick()
    elif scene == "confirm":
        draw_confirm()
    elif scene == "review":
        draw_review()


def finish_loading():
    global pending_welcome
    snap = screen.copy()
    go_menu()
    start_fade(snap, 0.9, 0.5)
    pending_welcome = not profile["welcomed"]      # первый запуск: попросим ввести имя


def skip_intro():
    global scene, scene_t0
    if scene == "intro":
        scene = "loading"
        scene_t0 = time.time()
    elif scene == "loading":
        finish_loading()


def tick_scenes():
    """Время жизни заставки и загрузки."""
    global scene, scene_t0
    t = time.time() - scene_t0
    if scene == "intro":
        if t >= I_IN0 and not intro_done[0]:
            intro_done[0] = True
            play_event("pad")
        if t >= I_OUT0 and not intro_done[1]:
            intro_done[1] = True
            play_event("pad")
        if t >= INTRO_TOTAL:
            scene = "loading"
            scene_t0 = time.time()
    elif scene == "loading":
        if t >= LOADING_SECONDS + 0.7 and trans["phase"] is None:
            finish_loading()


def handle_press(pos):
    """Нажатие: вдавливание кнопки, тихий звук, плавный переход между экранами."""
    if trans["phase"] is not None:
        return
    if scene in ("intro", "loading"):
        if ALLOW_SKIP:
            skip_intro()
        return
    hit = None
    for rect in reversed(btn_registry):
        if rect.collidepoint(pos):
            hit = rect
            break
    before = scene
    snap = None
    if hit is not None:
        press.update(rect=hit, t=time.time(), held=True)
        play_event("click")
        draw_scene()                 # кадр с вдавленной кнопкой - для затухающего снимка
        snap = screen.copy()
    on_click(pos)
    if snap is not None and scene != before and (before, scene) not in NO_FADE:
        start_fade(snap)


# ---------- аватары: круглые флаги и аватар по умолчанию ----------
def star_pts(cx, cy, R, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        ang = rot + i * math.pi / 5
        rad = R if i % 2 == 0 else R * 0.4
        pts.append((int(cx + rad * math.cos(ang)), int(cy + rad * math.sin(ang))))
    return pts


def draw_flag(f, key, S):
    def band(color, x, y, w, h):
        pygame.draw.rect(f, color, (int(x), int(y), max(1, int(w) + 1), max(1, int(h) + 1)))
    t = S / 3.0
    if key == "ru":
        band((255, 255, 255), 0, 0, S, t)
        band((0, 57, 166), 0, t, S, t)
        band((213, 43, 30), 0, 2 * t, S, t)
    elif key == "de":
        band((0, 0, 0), 0, 0, S, t)
        band((221, 0, 0), 0, t, S, t)
        band((255, 206, 0), 0, 2 * t, S, t)
    elif key == "fr":
        band((0, 85, 164), 0, 0, t, S)
        band((255, 255, 255), t, 0, t, S)
        band((239, 65, 53), 2 * t, 0, t, S)
    elif key == "it":
        band((0, 146, 70), 0, 0, t, S)
        band((244, 245, 240), t, 0, t, S)
        band((206, 43, 55), 2 * t, 0, t, S)
    elif key == "ua":
        band((0, 87, 184), 0, 0, S, S / 2.0)
        band((255, 215, 0), 0, S / 2.0, S, S / 2.0)
    elif key == "in":
        band((255, 153, 51), 0, 0, S, t)
        band((255, 255, 255), 0, t, S, t)
        band((19, 136, 8), 0, 2 * t, S, t)
        c = S // 2
        r = max(2, int(S * 0.11))
        pygame.draw.circle(f, (0, 0, 128), (c, c), r, max(1, S // 60))
        for i in range(12):
            a = i * math.pi / 6
            pygame.draw.line(f, (0, 0, 128), (c, c), (int(c + r * math.cos(a)), int(c + r * math.sin(a))), 1)
    elif key == "kz":
        f.fill((0, 175, 202, 255))
        y = (254, 200, 0)
        cx, cy, r = S // 2, int(S * 0.42), max(2, int(S * 0.15))
        pygame.draw.circle(f, y, (cx, cy), r)
        for i in range(16):
            a = i * math.pi / 8
            pygame.draw.line(f, y, (int(cx + math.cos(a) * r * 1.2), int(cy + math.sin(a) * r * 1.2)),
                             (int(cx + math.cos(a) * r * 1.6), int(cy + math.sin(a) * r * 1.6)), max(1, S // 50))
        pts = [(0.20, 0.68), (0.35, 0.60), (0.50, 0.70), (0.65, 0.60), (0.80, 0.68), (0.50, 0.80)]
        pygame.draw.polygon(f, y, [(int(a * S), int(b * S)) for a, b in pts])
    elif key == "gb":
        f.fill((1, 33, 105, 255))
        w1 = max(2, int(S * 0.22))
        w2 = max(1, int(S * 0.09))
        for a, b in (((0, 0), (S, S)), ((S, 0), (0, S))):
            pygame.draw.line(f, (255, 255, 255), a, b, w1)
            pygame.draw.line(f, (200, 16, 46), a, b, w2)
        band((255, 255, 255), S * 0.5 - S * 0.16, 0, S * 0.32, S)
        band((255, 255, 255), 0, S * 0.5 - S * 0.16, S, S * 0.32)
        band((200, 16, 46), S * 0.5 - S * 0.09, 0, S * 0.18, S)
        band((200, 16, 46), 0, S * 0.5 - S * 0.09, S, S * 0.18)
    elif key == "cn":
        f.fill((222, 41, 16, 255))
        y = (255, 222, 0)
        pygame.draw.polygon(f, y, star_pts(S * 0.28, S * 0.30, S * 0.18))
        for px, py in ((0.52, 0.14), (0.62, 0.26), (0.62, 0.42), (0.52, 0.54)):
            pygame.draw.polygon(f, y, star_pts(S * px, S * py, S * 0.06))
    elif key == "us":
        h = S / 13.0
        for i in range(13):
            band((178, 34, 52) if i % 2 == 0 else (255, 255, 255), 0, i * h, S, h)
        band((60, 59, 110), 0, 0, S * 0.5, h * 7)
        for r_ in range(4):
            for c_ in range(4):
                pygame.draw.circle(f, (255, 255, 255),
                                   (int(S * (0.06 + c_ * 0.11)), int(h * (0.9 + r_ * 1.7))),
                                   max(1, int(S * 0.016)))
    elif key == "br":
        f.fill((0, 155, 58, 255))
        pygame.draw.polygon(f, (254, 223, 0), [(int(S * 0.5), int(S * 0.12)), (int(S * 0.9), int(S * 0.5)),
                                               (int(S * 0.5), int(S * 0.88)), (int(S * 0.1), int(S * 0.5))])
        pygame.draw.circle(f, (0, 39, 118), (S // 2, S // 2), max(2, int(S * 0.2)))
        pygame.draw.arc(f, (255, 255, 255),
                        pygame.Rect(int(S * 0.31), int(S * 0.40), int(S * 0.38), int(S * 0.28)),
                        0.3, 2.85, max(1, S // 40))
    elif key == "by":
        band((200, 16, 46), 0, 0, S, S * 2 / 3.0)
        band((0, 132, 61), 0, S * 2 / 3.0, S, S / 3.0)
        band((255, 255, 255), 0, 0, S * 0.14, S)
        for i in range(5):
            cy_ = S * (i + 0.5) / 5.0
            cx_ = S * 0.07
            d = S * 0.045
            pygame.draw.polygon(f, (200, 16, 46), [(int(cx_), int(cy_ - d)), (int(cx_ + d), int(cy_)),
                                                   (int(cx_), int(cy_ + d)), (int(cx_ - d), int(cy_))])


def render_avatar(key, S):
    f = pygame.Surface((S, S), pygame.SRCALPHA)
    f.fill((255, 255, 255, 255))
    if key == "default":              # как у человека без аватарки: голова и плечи
        f.fill((96, 108, 130, 255))
        col = (232, 235, 242, 255)
        pygame.draw.circle(f, col, (S // 2, int(S * 0.38)), max(2, int(S * 0.17)))
        pygame.draw.ellipse(f, col, pygame.Rect(int(S * 0.17), int(S * 0.60), int(S * 0.66), int(S * 0.80)))
    elif key.startswith("p_"):
        draw_split_piece(f, key[2:], S)
    elif key.startswith("m_"):
        draw_mark_avatar(f, key[2:], S)
    elif key == "newyear":
        draw_newyear_avatar(f, S)
    else:
        draw_flag(f, key, S)
    mask = pygame.Surface((S, S), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), (S // 2, S // 2), S // 2)
    f.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    pygame.draw.circle(f, (25, 25, 30, 255), (S // 2, S // 2), S // 2, max(1, S // 45))
    return f


_avatar_cache = {}


def get_avatar(key, size):
    k = (key, size)
    if k not in _avatar_cache:
        _avatar_cache[k] = render_avatar(key, size)
    return _avatar_cache[k]


# ---------- новые фоны: белый градиент и «стикеры» из фигур ----------
def render_bg_white(w, h):
    s = pygame.Surface((w, h))
    top, bot = (255, 255, 255), (148, 150, 156)
    for y in range(h):
        pygame.draw.line(s, lerp(top, bot, y / float(max(1, h - 1))), (0, y), (w, y))
    return s


_sticker_cache = {}


def sticker_sprite(name, size):
    """Фигура с белой «наклейкой»-обводкой."""
    k = (name, size)
    if k not in _sticker_cache:
        base = render_piece(name, size, "classic")
        white = base.copy()
        white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGB_ADD)
        b = max(2, int(size * 0.05))
        out = pygame.Surface((size + 2 * b, size + 2 * b), pygame.SRCALPHA)
        for dx in (-b, 0, b):
            for dy in (-b, 0, b):
                if dx or dy:
                    out.blit(white, (b + dx, b + dy))
        out.blit(base, (b, b))
        _sticker_cache[k] = out
    return _sticker_cache[k]


def render_bg_stickers(w, h):
    s = pygame.Surface((w, h))
    top, bot = (70, 78, 96), (44, 50, 66)
    for y in range(h):
        pygame.draw.line(s, lerp(top, bot, y / float(max(1, h - 1))), (0, y), (w, y))
    rng = random.Random(7)
    m = min(w, h)
    sizes = [max(24, int(m * f)) for f in (0.17, 0.23, 0.30)]
    names = [c + t for c in "wb" for t in "PNBRQK"]
    step = max(10, int(sizes[1] * 0.62))
    items = []
    y = -step // 2
    while y < h + step:
        x = -step // 2 + (step // 2 if (y // step) % 2 else 0)
        while x < w + step:
            items.append((x + rng.randint(-step // 4, step // 4), y + rng.randint(-step // 4, step // 4)))
            x += step
        y += step
    rng.shuffle(items)
    for cx, cy in items:
        spr = sticker_sprite(rng.choice(names), rng.choice(sizes))
        rot = pygame.transform.rotate(spr, rng.randint(-40, 40))
        s.blit(rot, (cx - rot.get_width() // 2, cy - rot.get_height() // 2))
    veil = pygame.Surface((w, h))
    veil.fill((10, 12, 20))
    veil.set_alpha(95)
    s.blit(veil, (0, 0))
    return s


# ---------- цвет текста поверх фона (на белом фоне - тёмный) ----------
TXT = WHITE
TXT_SUB = (200, 200, 200)
TXT_DIM = (150, 150, 150)


def set_text_colors(light_bg):
    global TXT, TXT_SUB, TXT_DIM
    if light_bg:
        TXT, TXT_SUB, TXT_DIM = (24, 26, 32), (70, 72, 80), (105, 108, 116)
    else:
        TXT, TXT_SUB, TXT_DIM = WHITE, (200, 200, 200), (150, 150, 150)


# ---------- значки оценок ----------
def draw_book_icon(cx, cy, R):
    k = R / 10.0

    def P(x, y):
        return (int(cx + x * k), int(cy + y * k))
    pygame.draw.polygon(screen, WHITE, [P(-6.2, -4.2), P(-0.6, -2.8), P(-0.6, 5.2), P(-6.2, 3.8)])
    pygame.draw.polygon(screen, WHITE, [P(6.2, -4.2), P(0.6, -2.8), P(0.6, 5.2), P(6.2, 3.8)])
    ink = MARKS["book"][1]
    lw = max(1, int(k * 0.4))
    pygame.draw.line(screen, ink, P(0, -2.6), P(0, 5.0), lw)
    for dy in (-0.8, 1.2, 3.0):
        pygame.draw.line(screen, ink, P(-5.0, dy - 0.7), P(-1.8, dy), lw)
        pygame.draw.line(screen, ink, P(5.0, dy - 0.7), P(1.8, dy), lw)


# ---------- подсказка «как лучше было сыграть» ----------
def hint_items(hint, color):
    """Элементы подсказки: мини-фигуры нужного цвета и клетки."""
    sz = max(18, int(font_mid.get_height() * 1.5))
    theme = profile["pieces"]

    def icon(t):
        return ("icon", scaled_piece(theme, color + t, sz))

    def text(s):
        return ("text", font_mid.render(s, True, TXT))
    if hint["kind"] == "castle":
        return [icon("K"), icon("R"), text(hint["side"])]
    if hint["kind"] == "promo":
        return [icon("P"), text("%s - %s" % (hint["from"], hint["to"])), ("arrow", None), icon(hint["piece"])]
    return [icon(hint["piece"]), text("%s - %s" % (hint["from"], hint["to"]))]


def items_width(items):
    sp = int(cell * 0.12)
    total = 0
    for i, (kind, surf) in enumerate(items):
        if kind == "gap":
            total += surf
            continue
        total += int(font_mid.get_height() * 0.9) if kind == "arrow" else surf.get_width()
        if i + 1 < len(items) and items[i + 1][0] != "gap":
            total += sp
    return total


def draw_items(items, cx, cy):
    sp = int(cell * 0.12)
    x = cx - items_width(items) // 2
    for i, (kind, surf) in enumerate(items):
        if kind == "gap":
            x += surf
            continue
        if kind == "arrow":
            wd = int(font_mid.get_height() * 0.9)
            hh = font_mid.get_height() // 2
            pygame.draw.polygon(screen, TXT, [(x, cy - hh // 2), (x + wd - 2, cy), (x, cy + hh // 2)])
        else:
            wd = surf.get_width()
            screen.blit(surf, (x, cy - surf.get_height() // 2))
        x += wd
        if i + 1 < len(items) and items[i + 1][0] != "gap":
            x += sp


# ---------- профиль и статистика ----------
stats_done = False
star_game = None            # ключ «звезды» в партии со звёздами (или None)
chip_rect_cache = pygame.Rect(0, 0, 10, 10)


def record_result(result):
    """Учёт партии против бота: результат win / loss / draw (один раз за партию)."""
    global stats_done
    if stats_done:
        return
    stats_done = True
    profile["games"] += 1
    if result == "win":
        profile["wins"] += 1
    elif result == "loss":
        profile["losses"] += 1
    save_profile()


def draw_chip():
    """Аватар, ник и эло в левом верхнем углу главного меню."""
    global chip_rect_cache
    pad = int(cell * 0.12)
    D = int(cell * 0.7)
    img = font_text.render("%s (%d)" % (nick_text(), profile["elo"]), True, WHITE)
    m = int(cell * 0.2)
    rect = pygame.Rect(m, m, pad + D + int(cell * 0.2) + img.get_width() + pad * 2, D + 2 * pad)
    chip_rect_cache = rect
    face = button_face(rect, rect.height // 2, (62, 60, 56))
    screen.blit(get_avatar(profile["avatar"], D), (face.x + pad, face.y + pad))
    screen.blit(img, (face.x + pad + D + int(cell * 0.2), face.centery - img.get_height() // 2))


def draw_profile():
    draw_bg()
    t = font_text.render(T("Профиль", "Profile"), True, TXT)
    screen.blit(t, t.get_rect(center=(W // 2, int(cell * 0.45))))
    D = int(cell * 2.0)
    screen.blit(get_avatar(profile["avatar"], D), (W // 2 - D // 2, int(cell * 1.15)))
    nm = font_title.render(nick_text(), True, TXT)
    screen.blit(nm, nm.get_rect(center=(W // 2, int(cell * 3.65))))
    rows = [(T("Эло", "Elo"), profile["elo"]),
            (T("Сыграно партий", "Games played"), profile["games"]),
            (T("Побед", "Wins"), profile["wins"]),
            (T("Поражений", "Losses"), profile["losses"])]
    y = int(cell * 4.3)
    for label, value in rows:
        rect = pygame.Rect((W - MW) // 2, y, MW, int(cell * 0.7))
        pygame.draw.rect(screen, (62, 60, 56), rect, border_radius=14)
        a = font_text.render(label, True, (215, 215, 215))
        b = font_text.render(str(value), True, GOLD)
        screen.blit(a, (rect.x + int(cell * 0.3), rect.centery - a.get_height() // 2))
        screen.blit(b, (rect.right - int(cell * 0.3) - b.get_width(), rect.centery - b.get_height() // 2))
        y += int(cell * 0.85)
    draw_button(btn_back, T("Назад", "Back"))


# ---------- ввод ника: предупреждение и «отказ» ----------
nick_flash_t = 0.0


def nick_flash():
    global nick_flash_t
    nick_flash_t = time.time()
    play_event("deny")


# ---------- новый год: ёлка, подарки, сугробы, колпак и борода Деда Мороза, леденцы ----------
def draw_drift(surf, cx, cy, rx, ry):
    """Сугроб: белый эллипс с голубой тенью снизу."""
    cx, cy, rx, ry = int(cx), int(cy), max(2, int(rx)), max(2, int(ry))
    pygame.draw.ellipse(surf, (200, 214, 238), (cx - rx, cy - ry + max(1, ry // 7), 2 * rx, 2 * ry))
    pygame.draw.ellipse(surf, (246, 249, 255), (cx - rx, cy - ry, 2 * rx, 2 * ry))


def draw_gift(surf, x, y, s, col, ribbon=(250, 215, 80)):
    """Подарок: коробка с лентой и бантом. (x, y) - левый верхний угол, s - сторона."""
    x, y, s = int(x), int(y), max(6, int(s))
    pygame.draw.rect(surf, col, (x, y, s, s), border_radius=max(1, s // 10))
    pygame.draw.rect(surf, lerp(col, (0, 0, 0), 0.35), (x, y, s, s), max(1, s // 14), border_radius=max(1, s // 10))
    rw = max(2, s // 5)
    pygame.draw.rect(surf, ribbon, (x + (s - rw) // 2, y, rw, s))
    pygame.draw.rect(surf, ribbon, (x, y + (s - rw) // 2, s, rw))
    bw, bh = max(3, s // 3), max(3, s // 4)
    pygame.draw.ellipse(surf, ribbon, (x + s // 2 - bw, y - bh + 1, bw, bh))
    pygame.draw.ellipse(surf, ribbon, (x + s // 2, y - bh + 1, bw, bh))
    pygame.draw.circle(surf, lerp(ribbon, (0, 0, 0), 0.25), (x + s // 2, y), max(2, s // 9))


def draw_fir(surf, cx, base_y, h, decorated=False):
    """Ёлка из четырёх ярусов. decorated: гирлянда, шары и звезда на макушке; иначе - со снежными шапочками."""
    cx, base_y, h = int(cx), int(base_y), max(12, int(h))
    tw, tl = max(2, int(h * 0.09)), max(3, int(h * 0.09))
    pygame.draw.rect(surf, (96, 62, 36), (cx - tw // 2, base_y - tl, tw, tl + 1))
    tops = (0.00, 0.20, 0.40, 0.60)
    bots = (0.36, 0.54, 0.72, 0.90)
    halfs = (0.15, 0.22, 0.29, 0.36)
    top = base_y - h
    ol = max(1, h // 90)
    for i in range(4):
        y0, y1 = top + int(h * tops[i]), top + int(h * bots[i])
        hw = max(3, int(h * halfs[i]))
        pts = [(cx, y0), (cx - hw, y1), (cx + hw, y1)]
        pygame.draw.polygon(surf, (30, 112, 58) if i % 2 == 0 else (40, 134, 70), pts)
        pygame.draw.polygon(surf, (16, 66, 34), pts, ol)
        if not decorated:
            sw, sy = hw * 0.42, y0 + (y1 - y0) * 0.42
            pygame.draw.polygon(surf, (244, 248, 255), [(cx, y0), (int(cx - sw), int(sy)), (int(cx + sw), int(sy))])
    if decorated:
        for i in range(1, 4):                                # гирлянда
            y0, y1 = top + int(h * tops[i]), top + int(h * bots[i])
            hw = int(h * halfs[i])
            ym = y0 + (y1 - y0) * 0.55
            pts = []
            for k in range(9):
                t = k / 8.0
                pts.append((int(cx - hw * 0.62 + hw * 1.24 * t), int(ym + math.sin(t * math.pi) * (y1 - y0) * 0.16)))
            pygame.draw.lines(surf, (250, 212, 72), False, pts, max(1, h // 70))
        cols = ((228, 48, 56), (70, 130, 240), (250, 212, 72), (238, 120, 200))
        spots = ((-0.08, 0.30), (0.10, 0.44), (-0.17, 0.58), (0.20, 0.64), (0.0, 0.74), (-0.26, 0.80), (0.28, 0.84))
        for j, (dx, fy) in enumerate(spots):
            bx, by, r = cx + int(dx * h), top + int(h * fy), max(2, int(h * 0.032))
            pygame.draw.circle(surf, cols[j % 4], (bx, by), r)
            pygame.draw.circle(surf, (255, 255, 255), (bx - r // 3, by - r // 3), max(1, r // 3))
        st = star_pts(cx, top - int(h * 0.01), max(4, int(h * 0.11)))
        pygame.draw.polygon(surf, (255, 214, 60), st)
        pygame.draw.polygon(surf, (190, 140, 20), st, max(1, h // 100))


def draw_newyear_avatar(f, S):
    """Аватар: ночное небо со звёздами и снегом, наряженная ёлка стоит в сугробе."""
    for y in range(S):
        pygame.draw.line(f, lerp((8, 14, 46), (44, 62, 122), y / float(max(1, S - 1))), (0, y), (S, y))
    rnd = random.Random(3)
    for _ in range(26):
        pygame.draw.circle(f, (255, 255, 232), (rnd.randint(0, S), rnd.randint(0, int(S * 0.62))), max(1, S // 90))
    pygame.draw.circle(f, (250, 246, 205), (int(S * 0.20), int(S * 0.20)), max(3, int(S * 0.07)))      # месяц
    pygame.draw.circle(f, lerp((8, 14, 46), (44, 62, 122), 0.18), (int(S * 0.23), int(S * 0.18)), max(3, int(S * 0.06)))
    draw_drift(f, S * 0.14, S * 1.02, S * 0.34, S * 0.17)
    draw_drift(f, S * 0.90, S * 1.02, S * 0.34, S * 0.15)
    draw_drift(f, S * 0.5, S * 1.0, S * 0.58, S * 0.22)
    draw_fir(f, S * 0.5, S * 0.84, S * 0.66, True)
    draw_drift(f, S * 0.5, S * 0.90, S * 0.20, S * 0.075)                 # ёлка стоит в сугробе
    for _ in range(36):                                                  # падающий снег
        pygame.draw.circle(f, (255, 255, 255), (rnd.randint(0, S), rnd.randint(0, S)), max(1, S // 70))


def render_bg_newyear(w, h):
    """Фон: небо сверху, сугробы снизу, ёлки; одна наряженная со звездой и подарками под ней."""
    s = pygame.Surface((w, h))
    horizon = int(h * 0.62)
    for y in range(h):
        if y < horizon:
            col = lerp((10, 18, 58), (112, 140, 206), y / float(max(1, horizon)))
        else:
            col = lerp((222, 232, 250), (196, 210, 238), (y - horizon) / float(max(1, h - horizon)))
        pygame.draw.line(s, col, (0, y), (w, y))
    m = min(w, h)
    rnd = random.Random(8)
    for _ in range(int(w * h / 9000.0) + 12):
        pygame.draw.circle(s, (255, 255, 236), (rnd.randint(0, w), rnd.randint(0, int(horizon * 0.8))), max(1, int(m / 380)))
    for i in range(10):                                                   # дальние ёлки на горизонте
        draw_fir(s, rnd.uniform(0, w), horizon + m * 0.03, m * rnd.uniform(0.10, 0.18), False)
    for i in range(6):
        draw_drift(s, w * (i + 0.5) / 6.0, horizon + h * 0.05 + (i % 2) * h * 0.03, w * 0.20, h * 0.06)
    for i in range(3):                                                    # ёлки поближе
        draw_fir(s, w * (0.10 + 0.22 * i), h * 0.80, m * (0.30 + 0.05 * (i % 2)), False)
    draw_drift(s, w * 0.5, h * 1.03, w * 0.8, h * 0.19)
    th = min(h * 0.50, w * 0.68)
    tx, tb = w * 0.70, h * 0.88
    draw_fir(s, tx, tb, th, True)
    draw_drift(s, tx, tb + th * 0.03, th * 0.30, th * 0.07)
    gs = th * 0.15
    for k, (dx, col) in enumerate(((-0.22, (214, 40, 54)), (-0.02, (60, 120, 230)), (0.20, (40, 160, 90)), (0.08, (238, 120, 200)))):
        sz = gs * (1.0 if k != 3 else 0.7)
        draw_gift(s, tx + dx * th - sz / 2, tb + th * (0.015 + 0.01 * (k % 2)) - sz, sz, col)
    for _ in range(int(w * h / 7000.0) + 20):                              # падающий снег
        pygame.draw.circle(s, (255, 255, 255), (rnd.randint(0, w), rnd.randint(0, h)), max(1, int(m / 300)))
    return s


def draw_santa_hat(surf, cx, y_base, width, ratio=0.72):
    """Колпак Деда Мороза: красный конус с белой опушкой и помпоном (cx, y_base - середина опушки)."""
    cx, y_base, wv = int(cx), int(y_base), max(10, int(width))
    hh = int(wv * ratio)
    band = max(4, int(wv * 0.22))
    tip = (cx + int(wv * 0.42), y_base - hh)
    pts = [(cx - wv // 2, y_base), (cx - int(wv * 0.40), y_base - int(hh * 0.50)),
           (cx - int(wv * 0.22), y_base - int(hh * 0.86)), (cx + int(wv * 0.12), y_base - int(hh * 0.97)), tip,
           (cx + int(wv * 0.40), y_base - int(hh * 0.40)), (cx + wv // 2, y_base)]
    pygame.draw.polygon(surf, (206, 36, 46), pts)
    pygame.draw.polygon(surf, (122, 16, 26), pts, max(1, wv // 30))
    fur = pygame.Rect(cx - wv // 2 - band // 3, y_base - band // 2, wv + 2 * (band // 3), band)
    pygame.draw.rect(surf, (248, 248, 252), fur, border_radius=band // 2)
    pygame.draw.rect(surf, (178, 184, 200), fur, max(1, wv // 34), border_radius=band // 2)
    pr = max(3, int(wv * 0.12))
    pygame.draw.circle(surf, (248, 248, 252), tip, pr)
    pygame.draw.circle(surf, (178, 184, 200), tip, pr, max(1, wv // 34))


def decorate_king(s, size, beard=False):
    """Колпак Деда Мороза на «голове» короля (крест) и, если нужно, борода на плечах."""
    S = size * 0.9

    def P(x, y):
        return (int(size / 2.0 + x * S), int(size / 2.0 + y * S))
    if beard:
        pts = [P(-0.22, -0.19), P(-0.21, -0.06), P(-0.15, 0.05), P(-0.07, 0.13), P(0.0, 0.17), P(0.07, 0.13),
               P(0.15, 0.05), P(0.21, -0.06), P(0.22, -0.19), P(0.10, -0.15), P(0.0, -0.17), P(-0.10, -0.15)]
        pygame.draw.polygon(s, (250, 250, 252), pts)
        pygame.draw.polygon(s, (150, 155, 172), pts, max(1, size // 70))
        for sx in (-1, 1):
            r = pygame.Rect(0, 0, int(0.12 * S), int(0.05 * S))
            r.center = P(sx * 0.07, -0.14)
            pygame.draw.ellipse(s, (250, 250, 252), r)
            pygame.draw.ellipse(s, (150, 155, 172), r, max(1, size // 90))
    hx, hy = P(0.0, -0.215)
    draw_santa_hat(s, hx, hy, int(0.30 * S), 0.85)


_santa_cache = {}


def santa_king(size):
    size = max(16, int(size))
    if size not in _santa_cache:
        s = render_piece("wK", size, "_king")
        decorate_king(s, size, True)
        _santa_cache[size] = s
    return _santa_cache[size]


# ---------- конфеты и подарки (эффект при взятии) ----------
_candy_cache = {}
CANDY_COLORS = ((220, 40, 52), (40, 170, 86), (250, 204, 56), (66, 124, 232), (240, 112, 190))


def candy_sprite(kind, ci, size):
    """kind: 0 - леденец на палочке, 1 - конфета в фантике, 2 - подарок."""
    size = max(8, (int(size) // 2) * 2)
    key = (kind, ci % 5, size)
    if key not in _candy_cache:
        S = size
        s = pygame.Surface((S, S), pygame.SRCALPHA)
        col = CANDY_COLORS[ci % 5]
        c = S // 2
        if kind == 0:
            pygame.draw.line(s, (240, 240, 240), (c, c), (c, S - 2), max(2, S // 9))
            R = int(S * 0.32)
            pygame.draw.circle(s, col, (c, int(S * 0.38)), R)
            pygame.draw.circle(s, (255, 255, 255), (c, int(S * 0.38)), max(2, int(R * 0.66)), max(1, S // 12))
            pygame.draw.circle(s, (255, 255, 255), (c, int(S * 0.38)), max(1, int(R * 0.30)), max(1, S // 12))
            pygame.draw.circle(s, lerp(col, (0, 0, 0), 0.4), (c, int(S * 0.38)), R, max(1, S // 22))
        elif kind == 1:
            body = pygame.Rect(int(S * 0.28), int(S * 0.34), int(S * 0.44), int(S * 0.32))
            for side in (-1, 1):
                x0 = c + side * int(S * 0.22)
                x1 = c + side * int(S * 0.46)
                pygame.draw.polygon(s, lerp(col, (255, 255, 255), 0.35),
                                    [(x0, c), (x1, c - int(S * 0.18)), (x1, c + int(S * 0.18))])
            pygame.draw.ellipse(s, col, body)
            pygame.draw.line(s, (255, 255, 255), (body.x + body.w // 3, body.y + 2), (body.x + body.w // 3, body.bottom - 2), max(1, S // 14))
            pygame.draw.ellipse(s, lerp(col, (0, 0, 0), 0.4), body, max(1, S // 22))
        else:
            side = int(S * 0.62)
            draw_gift(s, c - side // 2, int(S * 0.30), side, col)
        _candy_cache[key] = s
    return _candy_cache[key]


CANDY_PARTS = []
_cr = random.Random(11)
for _i in range(18):
    CANDY_PARTS.append((_i * (2 * math.pi / 18) + _cr.uniform(-0.15, 0.15), _cr.uniform(0.9, 1.9), _i % 3, _cr.randint(0, 4)))


def draw_candy_burst(mx, my, k, piece_img):
    """Съеденная фигура рассыпается на маленькие леденцы и подарки."""
    k = max(0.0, min(1.0, k))
    if k < 0.3:
        a = 1.0 - k / 0.3
        sz = max(2, int(cell * (1.0 - 0.45 * (k / 0.3))))
        img = pygame.transform.smoothscale(piece_img, (sz, sz))
        img.set_alpha(int(255 * a))
        screen.blit(img, (int(mx - sz / 2), int(my - sz / 2)))
    fade = 1.0 if k < 0.65 else max(0.0, 1.0 - (k - 0.65) / 0.35)
    size = max(8, int(cell * 0.34))
    e = smoothstep(min(1.0, k * 1.15))
    for ang, spd, kind, ci in CANDY_PARTS:
        px = mx + math.cos(ang) * spd * cell * 0.95 * e
        py = my + math.sin(ang) * spd * cell * 0.95 * e + cell * 0.7 * k * k
        spr = candy_sprite(kind, ci, size)
        spr.set_alpha(int(255 * fade))
        screen.blit(spr, (int(px - spr.get_width() / 2), int(py - spr.get_height() / 2)))
        spr.set_alpha(255)


# ---------- новые аватары: раздвоенные фигуры и значки оценок ----------
_font_cache = {}


def get_font(size):
    size = max(8, int(size))
    if size not in _font_cache:
        _font_cache[size] = load_font(size)
    return _font_cache[size]


def draw_split_piece(f, name, S):
    """Фигура пополам по диагонали: одна половина белая, другая чёрная; фон - деревянная доска."""
    t = {"pawn": "P", "rook": "R", "knight": "N", "bishop": "B", "queen": "Q", "king": "K"}[name]
    light, dark = BOARD_THEMES["wooden"][0], BOARD_THEMES["wooden"][1]
    sq = S / 4.0
    for r in range(4):
        for c in range(4):
            pygame.draw.rect(f, light if (r + c) % 2 == 0 else dark,
                             (int(c * sq), int(r * sq), int(sq) + 1, int(sq) + 1))
    ps = int(S * 0.86)
    white = render_piece("w" + t, ps, "classic")
    black = render_piece("b" + t, ps, "classic")
    mask = pygame.Surface((ps, ps), pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255), [(0, 0), (ps, 0), (0, ps)])     # верхняя-левая половина
    black.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    both = pygame.Surface((ps, ps), pygame.SRCALPHA)
    both.blit(white, (0, 0))
    both.blit(black, (0, 0))
    f.blit(both, ((S - ps) // 2, (S - ps) // 2))


def draw_mark_avatar(f, name, S):
    """Круглая отметка разбора партии в виде аватара."""
    color = MARKS[name][1]
    f.fill((color[0], color[1], color[2], 255))
    pygame.draw.circle(f, (255, 255, 255, 255), (S // 2, S // 2), int(S * 0.46), max(2, S // 28))
    if name == "best":
        pygame.draw.polygon(f, (255, 255, 255), star_pts(S / 2.0, S * 0.53, S * 0.30))
    else:
        ink = (45, 35, 0) if name == "inaccuracy" else (255, 255, 255)
        img = get_font(int(S * 0.5)).render(MARKS[name][0], True, ink)
        f.blit(img, img.get_rect(center=(S // 2, S // 2)))


# ---------- что съедено (как на chess.com) ----------
PIECE_VALUE = {"P": 1, "N": 3, "B": 3, "R": 5, "Q": 9}
CAP_IC = max(14, int(cell * 0.40))
_room_below = (H - oy - 8 * cell - gb_h) // 2
if _room_below >= int(cell * 0.5) + 14 and oy >= int(cell * 0.5) * 2 + 16:
    CAP_MODE = "rows"          # ряды над и под доской
elif ox >= CAP_IC * 3 + 24:
    CAP_MODE = "sides"         # колонки слева и справа от доски
else:
    CAP_MODE = "none"


def captured_from(boards_before, entries):
    """cap['w'] - фигуры чёрных, которые взяли белые; cap['b'] - наоборот."""
    cap = {"w": [], "b": []}
    for board, e in zip(boards_before, entries):
        r, c, r2, c2 = e[:4]
        mover = board[r][c]
        if mover is None:
            continue
        target = board[r2][c2]
        if target:
            cap[mover[0]].append(target)
        elif mover[1] == "P" and c != c2:               # взятие на проходе
            cap[mover[0]].append(opp(mover[0]) + "P")
    return cap


def cap_value(pieces):
    return sum(PIECE_VALUE.get(p[1], 0) for p in pieces)


def cap_layout(pieces, adv, max_w):
    """Раскладка значков (с переносом строк): [(dx, dy, имя или None, текст)], высота."""
    step = int(CAP_IC * 0.55)
    gap = int(CAP_IC * 0.3)
    items = []
    x = y = 0
    for t in "QRBNP":
        group = [p for p in pieces if p[1] == t]
        for i, p in enumerate(group):
            if x + CAP_IC > max_w and x > 0:
                x = 0
                y += int(CAP_IC * 0.95)
            items.append((x, y, p, None))
            x += step if i + 1 < len(group) else CAP_IC
        if group:
            x += gap
    if adv > 0:
        items.append((x, y + CAP_IC // 4, None, "+%d" % adv))
    return items, y + CAP_IC


def draw_cap_items(items, x0, y0):
    theme = profile["pieces"]
    for dx, dy, name, text in items:
        if name:
            screen.blit(scaled_piece(theme, name, CAP_IC), (x0 + dx, y0 + dy))
        else:
            img = font_small.render(text, True, TXT_SUB)
            screen.blit(img, (x0 + dx, y0 + dy))


def draw_captures(cap, bottom_color, top_off=0, bottom_off=0):
    if CAP_MODE == "none":
        return
    top_color = opp(bottom_color)
    adv = cap_value(cap[bottom_color]) - cap_value(cap[top_color])      # перевес нижнего игрока
    if CAP_MODE == "rows":
        it, h = cap_layout(cap[top_color], max(0, -adv), 8 * cell)
        draw_cap_items(it, ox, oy - CAP_IC - 8)
        it, h = cap_layout(cap[bottom_color], max(0, adv), 8 * cell)
        draw_cap_items(it, ox, oy + 8 * cell + 8)
    else:
        pw = ox - 14
        it, h = cap_layout(cap[top_color], max(0, -adv), pw)
        draw_cap_items(it, 6, oy + top_off)
        it, h = cap_layout(cap[bottom_color], max(0, adv), pw)
        draw_cap_items(it, ox + 8 * cell + 8, oy + 8 * cell - h - bottom_off)


def draw_captures_game():
    top_off = COACH_SIDE_OFF if coach_game else 0
    bottom_off = (ROW_H + 8) if chess_clock["on"] else 0
    draw_captures(captured_from([s[0] for s in game.history], game.log), "b" if flip else "w",
                  top_off, bottom_off)


# ---------- плавное перемещение фигур ----------
MOVE_ANIM = 0.22
anim = {"t0": 0.0, "dur": 0.0, "scene": None, "moves": [], "hide": set(), "cap": None}


def anim_clear():
    anim["dur"] = 0.0


FX_TIME = {"none": 0.0, "shrink": 0.30, "candy": 0.90}


def start_move_anim(board_before, mv):
    """Скольжение фигуры (и ладьи при рокировке), затем эффект взятия."""
    r, c, r2, c2 = mv[:4]
    p = board_before[r][c]
    if p is None:
        return
    mv_list = [(p, (r, c), (r2, c2))]
    cap = board_before[r2][c2]
    cap_sq = (r2, c2)
    if cap is None and p[1] == "P" and c != c2:               # взятие на проходе
        cap = board_before[r][c2]
        cap_sq = (r, c2)
    if p[1] == "K" and abs(c2 - c) == 2:                      # рокировка
        if c2 == 6:
            mv_list.append((board_before[r][7], (r, 7), (r, 5)))
        else:
            mv_list.append((board_before[r][0], (r, 0), (r, 3)))
    fx = profile["effect"] if cap else "none"
    if fx == "candy" and "fx_candy" not in profile["unlocked"]:
        fx = "none"
    anim.update(t0=time.time(), dur=MOVE_ANIM + FX_TIME[fx], t_move=MOVE_ANIM, scene=scene,
                moves=mv_list, hide=set(m[2] for m in mv_list),
                cap=(cap, cap_sq) if cap else None, fx=fx)


def anim_elapsed():
    if anim["dur"] <= 0 or anim["scene"] != scene:
        return None
    el = time.time() - anim["t0"]
    if el >= anim["dur"]:
        anim["dur"] = 0.0
        return None
    return el


def anim_progress():
    if anim["dur"] <= 0 or anim["scene"] != scene:
        return None
    el = time.time() - anim["t0"]
    if el >= anim["dur"]:
        anim["dur"] = 0.0
        return None
    return el / anim["dur"]


# ---------- игра со звёздами: меню ----------
star_buttons, star_y0 = build_buttons([(k, STAR_BOTS[k]["ru"], STAR_BOTS[k]["en"], 0) for k in STAR_ORDER]
                                      + [("back", "Назад", "Back", 0)])


def draw_stars_menu():
    draw_bg()
    draw_title(T("Игра со звёздами", "Games with stars"), star_y0 - int(cell * 0.9))
    for key, ru, en, stars, rect in star_buttons:
        if key == "back":
            draw_menu_button(rect, T(ru, en), 0)
            continue
        cfg = STAR_BOTS[key]
        face = button_face(rect, 16)
        D = int(face.height * 0.7)
        cx, cy = face.x + int(cell * 0.12) + D // 2, face.centery
        pygame.draw.circle(screen, cfg["color"], (cx, cy), D // 2)
        pygame.draw.circle(screen, WHITE, (cx, cy), D // 2, 2)
        ini = font_text.render(cfg["initials"], True, WHITE)
        screen.blit(ini, ini.get_rect(center=(cx, cy)))
        name = font_text.render(T(ru, en), True, WHITE)
        desc = font_small.render(T(cfg["desc"][0], cfg["desc"][1]), True, (205, 205, 205))
        tx = cx + D // 2 + int(cell * 0.2)
        y = face.centery - (name.get_height() + desc.get_height()) // 2
        screen.blit(name, (tx, y))
        screen.blit(desc, (tx, y + name.get_height()))


def start_star(key):
    """Как рейтинговая партия (случайный цвет, без отмены хода), но без влияния на эло."""
    start_game(6, random.choice("wb"), rated=True, star=key)


def stars_click(pos):
    global scene
    if scene != "stars":
        return False
    key = hit_button(star_buttons, pos)
    if key == "back":
        scene = "play"
    elif key is not None:
        start_star(key)
    return True


# ===================== ВЕРСИЯ 8: тренер, часы, эффекты, испытания =====================
coach_game = False
coach_job = None
coach_ui = {"text": None, "t0": 0.0, "ply": -1, "greeted": False}
chess_clock = {"on": False, "w": 0.0, "b": 0.0, "last": 0.0}
timeout_loser = None
chal_game = None
reward_banner = {"t0": -100.0}
locked_msg = {"t0": -100.0}
pending_welcome = False
nick_first = False
BTN_SUB = {"blitz": ("на рейтинг", "rated"), "rapid": ("на рейтинг", "rated")}


def no_elo():
    """Партии со звёздами и испытания не меняют эло."""
    return star_game is not None or chal_game is not None


def over_now():
    return game.over or timeout_loser is not None


# ---------- замочек, «чёрно-белый» режим ----------
def gray_out(rect):
    sub = screen.subsurface(rect).copy()
    if hasattr(pygame.transform, "grayscale"):
        screen.blit(pygame.transform.grayscale(sub), rect.topleft)
    else:
        ov = pygame.Surface((rect.w, rect.h))
        ov.fill((110, 110, 110))
        ov.set_alpha(205)
        screen.blit(ov, rect.topleft)


def draw_lock_icon(cx, cy, s):
    s = max(10, int(s))
    gold = (240, 200, 70)
    pygame.draw.arc(screen, gold, pygame.Rect(int(cx - s * 0.28), int(cy - s * 0.62), int(s * 0.56), int(s * 0.8)),
                    0, math.pi, max(2, s // 9))
    body = pygame.Rect(int(cx - s * 0.4), int(cy - s * 0.18), int(s * 0.8), int(s * 0.62))
    pygame.draw.rect(screen, gold, body, border_radius=max(2, s // 8))
    pygame.draw.rect(screen, (90, 70, 20), body, 2, border_radius=max(2, s // 8))
    pygame.draw.circle(screen, (60, 45, 10), (int(cx), int(cy + s * 0.08)), max(2, s // 10))
    pygame.draw.rect(screen, (60, 45, 10), (int(cx - s * 0.03), int(cy + s * 0.08), max(2, s // 14), max(3, s // 6)))


# ---------- эффекты при взятии: плитки в косметике ----------
COS_FX_KEYS = list(EFFECT_KEYS)
TILES["fx"] = grid_rects(len(EFFECT_KEYS), 3, 1.0)
LOCKS = {("fx", "candy"): "fx_candy", ("avatars", "newyear"): "av_newyear",
         ("bg", "newyear"): "bg_newyear"}


def is_locked(kind, key):
    need = LOCKS.get((kind, key))
    return need is not None and need not in profile["unlocked"]


def paint_fx(inner, key):
    light, dark = BOARD_THEMES["wooden"][0], BOARD_THEMES["wooden"][1]
    S = max(8, min(inner.w, inner.h))
    sq = S // 4
    x0, y0 = inner.centerx - 2 * sq, inner.centery - 2 * sq
    for r in range(4):
        for c in range(4):
            pygame.draw.rect(screen, light if (r + c) % 2 == 0 else dark, (x0 + c * sq, y0 + r * sq, sq, sq))
    S = sq * 4
    cx, cy = x0 + S // 2, y0 + S // 2
    t = time.time()
    if key == "none":                              # крестик
        w = max(3, S // 12)
        pygame.draw.line(screen, (150, 30, 30), (int(x0 + S * 0.22), int(y0 + S * 0.22)), (int(x0 + S * 0.78), int(y0 + S * 0.78)), w)
        pygame.draw.line(screen, (150, 30, 30), (int(x0 + S * 0.78), int(y0 + S * 0.22)), (int(x0 + S * 0.22), int(y0 + S * 0.78)), w)
    elif key == "shrink":                          # пешка плавно сжимается и исчезает
        p = (t % 1.4) / 1.4
        sc = 1.0 if p < 0.2 else max(0.0, 1.0 - smoothstep((p - 0.2) / 0.6))
        sz = int(S * 0.62 * sc)
        if sz >= 3:
            img = pygame.transform.smoothscale(get_pieces("classic")["wP"], (sz, sz))
            screen.blit(img, (cx - sz // 2, cy - sz // 2))
    else:                                          # леденцы и подарки
        sz = max(10, int(S * 0.26))
        for i, (dx, dy, kind) in enumerate(((-0.24, -0.10, 0), (0.0, -0.22, 2), (0.24, -0.08, 1), (-0.10, 0.20, 1), (0.16, 0.22, 0))):
            spr = candy_sprite(kind, i, sz)
            spr.set_alpha(255)
            bob = math.sin(t * 3 + i) * S * 0.03
            screen.blit(spr, (int(cx + dx * S - spr.get_width() / 2), int(cy + dy * S + bob - spr.get_height() / 2)))


def choose_fx(k):
    profile["effect"] = k
    save_profile()


# ---------- уведомления: «получена косметика» и «закрыто» ----------
def grant_reward(code):
    if code not in profile["unlocked"]:
        profile["unlocked"].append(code)
        save_profile()
    reward_banner["t0"] = time.time()


def draw_banner():
    el = time.time() - reward_banner["t0"]
    if el < 0 or el > 2.7:
        return
    if el < 0.35:
        k = smoothstep(el / 0.35)
    elif el < 2.35:
        k = 1.0
    else:
        k = 1.0 - smoothstep((el - 2.35) / 0.35)
    img = font_text.render(T("Получена новая косметика", "New cosmetic received"), True, WHITE)
    w = img.get_width() + int(cell * 0.9)
    h = int(cell * 0.8)
    x = int(-w + (w + int(cell * 0.12)) * k)
    y = int(cell * 0.5)
    rect = pygame.Rect(x, y, w, h)
    pygame.draw.rect(screen, (40, 38, 46), rect, border_radius=16)
    pygame.draw.rect(screen, GOLD, rect, 3, border_radius=16)
    screen.blit(img, (x + int(cell * 0.3), y + (h - img.get_height()) // 2))


def draw_locked_msg():
    el = time.time() - locked_msg["t0"]
    if el < 0 or el > 2.2:
        return
    a = 255 if el < 1.2 else int(255 * (1 - (el - 1.2) / 1.0))
    imgs = [font_text.render(T("Пройдите испытание, чтобы", "Complete the challenge to"), True, (235, 50, 50)),
            font_text.render(T("получить этот предмет", "get this item"), True, (235, 50, 50))]
    w = max(i.get_width() for i in imgs) + 40
    h = sum(i.get_height() for i in imgs) + 30
    box = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(box, (20, 20, 24, 215), (0, 0, w, h), border_radius=14)
    y = 15
    for i in imgs:
        box.blit(i, ((w - i.get_width()) // 2, y))
        y += i.get_height()
    box.set_alpha(max(0, min(255, a)))
    screen.blit(box, box.get_rect(center=(W // 2, H // 2)))


# ---------- испытания ----------
def draw_chal_icon(kind, cx, cy, size):
    cx, cy, size = int(cx), int(cy), int(size)
    r = size // 2
    pygame.draw.circle(screen, (22, 32, 66), (cx, cy), r)
    if kind == "gift":
        s = int(size * 0.46)
        draw_gift(screen, cx - s // 2, cy - s // 2 + int(size * 0.08), s, (210, 40, 52))
    elif kind == "santa":
        img = santa_king(int(size * 0.92))
        screen.blit(img, (cx - img.get_width() // 2, cy - img.get_height() // 2))
    else:                                                  # «tree» и значок самого испытания
        draw_fir(screen, cx, cy + int(size * 0.40), int(size * 0.78), True)
    pygame.draw.circle(screen, (150, 150, 160), (cx, cy), r, 2)


CHAL_DONE_COL = (60, 190, 90)


def draw_progress_bar(rect, frac, text, col=GOLD):
    pygame.draw.rect(screen, (48, 48, 54), rect, border_radius=rect.h // 2)
    fw = int(rect.w * frac)
    if fw >= rect.h:
        pygame.draw.rect(screen, col, (rect.x, rect.y, fw, rect.h), border_radius=rect.h // 2)
    elif fw > 0:
        pygame.draw.rect(screen, col, (rect.x, rect.y, fw, rect.h))
    pygame.draw.rect(screen, (90, 90, 98), rect, 2, border_radius=rect.h // 2)
    img = font_small.render(text, True, WHITE)
    screen.blit(img, img.get_rect(center=rect.center))


def ny_done():
    return profile["ny_stage"] >= 3


def draw_ny_bar(rect):
    """Полоска прогресса: золотая, а после прохождения - зелёная с надписью «Испытание пройдено»."""
    if ny_done():
        draw_progress_bar(rect, 1.0, T("Испытание пройдено", "Challenge complete"), CHAL_DONE_COL)
    else:
        draw_progress_bar(rect, profile["ny_stage"] / 3.0, "%d/3" % profile["ny_stage"])


def chal_card_rect():
    return pygame.Rect((W - MW) // 2, int(cell * 1.7), MW, int(cell * 1.7))


def chal_rows():
    rh = int(cell * 1.35)
    gap = int(cell * 0.25)
    return [pygame.Rect((W - MW) // 2, int(cell * 2.4) + i * (rh + gap), MW, rh) for i in range(3)]


def draw_challenges():
    draw_bg()
    draw_title(T("Испытания", "Challenges"), int(cell * 0.9))
    face = button_face(chal_card_rect(), 18, (36, 78, 56) if ny_done() else (36, 56, 96))
    D = int(face.h * 0.62)
    draw_chal_icon("event", face.x + int(cell * 0.2) + D // 2, face.centery - int(cell * 0.12), D)
    tx = face.x + D + int(cell * 0.5)
    t = font_text.render(T("Новогоднее испытание", "New Year challenge"), True, WHITE)
    if t.get_width() > face.right - tx - int(cell * 0.2):
        t = font_small.render(T("Новогоднее испытание", "New Year challenge"), True, WHITE)
    screen.blit(t, (tx, face.y + int(cell * 0.2)))
    draw_ny_bar(pygame.Rect(tx, face.bottom - int(cell * 0.55), face.w - D - int(cell * 0.9), int(cell * 0.3)))
    draw_button(btn_back, T("Назад", "Back"))


def draw_chal_newyear():
    draw_bg()
    draw_title(T("Новый год", "New Year"), int(cell * 0.9))
    draw_ny_bar(pygame.Rect((W - MW) // 2, int(cell * 1.5), MW, int(cell * 0.3)))
    rows = chal_rows()
    stage = profile["ny_stage"]
    for i, rect in enumerate(rows):
        cfg = CHAL_BOTS[i]
        beaten, locked = i < stage, i > stage
        face = button_face(rect, 16, (52, 52, 58) if locked else (36, 56, 96))
        D = int(face.h * 0.72)
        cx, cy = face.x + int(cell * 0.25) + D // 2, face.centery
        draw_chal_icon(cfg["key"], cx, cy, D)
        if locked:
            gray_out(pygame.Rect(cx - D // 2, cy - D // 2, D, D))
            draw_lock_icon(cx, cy, D * 0.5)
        name = font_text.render(T(cfg["ru"], cfg["en"]), True, WHITE)
        status = T("Пройдено", "Beaten") if beaten else (T("Закрыто", "Locked") if locked else T("Доступно", "Available"))
        st = font_small.render(status, True, (120, 220, 130) if beaten else ((170, 170, 175) if locked else GOLD))
        tx = cx + D // 2 + int(cell * 0.25)
        yy = face.centery - (name.get_height() + st.get_height()) // 2
        screen.blit(name, (tx, yy))
        screen.blit(st, (tx, yy + name.get_height()))
        rs = int(face.h * 0.6)                         # награда за победу
        rx, ry = face.right - int(cell * 0.25) - rs, face.centery - rs // 2
        reward_rect = pygame.Rect(rx, ry, rs, rs)
        pygame.draw.rect(screen, (30, 30, 36), reward_rect, border_radius=10)
        if i == 0:
            screen.blit(get_avatar("newyear", rs), (rx, ry))
        elif i == 1:
            screen.blit(get_bg("newyear", rs, rs), (rx, ry))
        else:
            a, b = candy_sprite(0, 0, int(rs * 0.62)), candy_sprite(2, 2, int(rs * 0.62))
            screen.blit(a, (rx + int(rs * 0.03), ry + int(rs * 0.06)))
            screen.blit(b, (rx + rs - b.get_width() - int(rs * 0.03), ry + rs - b.get_height() - int(rs * 0.05)))
        if not beaten:
            gray_out(reward_rect)
            draw_lock_icon(rx + rs // 2, ry + rs // 2, rs * 0.5)
    for i in range(2):                                 # линия прохождения между испытаниями
        x = rows[i].x + int(cell * 0.25) + int(rows[i].h * 0.72) // 2
        col = GOLD if i < stage else (90, 90, 98)
        pygame.draw.line(screen, col, (x, rows[i].bottom), (x, rows[i + 1].top), 4)
    draw_button(btn_back, T("Назад", "Back"))


def start_chal(i):
    cfg = CHAL_BOTS[i]
    start_game(cfg["level"], random.choice("wb"), rated=True, chal=i)


def chal_reward(i):
    if i == profile["ny_stage"]:
        profile["ny_stage"] = min(3, profile["ny_stage"] + 1)
        grant_reward(CHAL_BOTS[i]["reward"])


def chal_click(pos):
    global scene
    if scene == "challenges":
        if chal_card_rect().collidepoint(pos):
            scene = "chal_newyear"
        elif btn_back.collidepoint(pos):
            go_menu()
        return True
    if scene == "chal_newyear":
        for i, rect in enumerate(chal_rows()):
            if rect.collidepoint(pos):
                if i > profile["ny_stage"]:
                    toast(T("Сначала победите предыдущего", "Beat the previous one first"))
                else:
                    start_chal(i)
        if btn_back.collidepoint(pos):
            scene = "challenges"
        return True
    return False


# ---------- тренер ----------
PSZ = int(cell * 0.95)
ROW_H = max(CAP_IC + 6, int(cell * 0.5))
COACH_SIDE_OFF = 0
if CAP_MODE == "rows" and oy >= ROW_H + PSZ + int(cell * 0.75):
    COACH_PAWN = pygame.Rect(ox, oy - ROW_H - 8 - PSZ - 6, PSZ, PSZ)
    COACH_BUBBLE = pygame.Rect(ox + PSZ + 10, COACH_PAWN.y, 8 * cell - PSZ - 10, PSZ)
elif CAP_MODE == "sides":
    COACH_PAWN = pygame.Rect(6, oy, PSZ, PSZ)
    COACH_BUBBLE = pygame.Rect(6 + PSZ + 8, oy, max(80, ox - 14 - PSZ - 8), int(PSZ * 1.9))
    COACH_SIDE_OFF = int(PSZ * 1.9) + 12
else:
    COACH_PAWN = pygame.Rect(6, 6, int(PSZ * 0.7), int(PSZ * 0.7))
    COACH_BUBBLE = pygame.Rect(COACH_PAWN.right + 8, 6, max(80, W - COACH_PAWN.right - 14), int(PSZ * 1.3))
_coach_cache = {"key": None, "surf": None}


def wrap_text(text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if cur and font.render(trial, True, WHITE).get_width() > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def coach_bubble_surface(text):
    key = (text, COACH_BUBBLE.w, COACH_BUBBLE.h)
    if _coach_cache["key"] != key:
        pad = max(8, int(cell * 0.1))
        for font in (font_mid, font_small):
            lines = wrap_text(text, font, COACH_BUBBLE.w - 2 * pad)
            lh = font.get_height()
            if len(lines) * lh + 2 * pad <= COACH_BUBBLE.h or font is font_small:
                break
        lines = lines[:max(1, (COACH_BUBBLE.h - 2 * pad) // lh)]
        surf = pygame.Surface((COACH_BUBBLE.w, COACH_BUBBLE.h), pygame.SRCALPHA)
        pygame.draw.rect(surf, (250, 247, 238, 255), (0, 0, COACH_BUBBLE.w, COACH_BUBBLE.h), border_radius=16)
        pygame.draw.rect(surf, (120, 100, 70, 255), (0, 0, COACH_BUBBLE.w, COACH_BUBBLE.h), 3, border_radius=16)
        y = pad
        for ln in lines:
            surf.blit(font.render(ln, True, (35, 32, 40)), (pad, y))
            y += lh
        _coach_cache["key"] = key
        _coach_cache["surf"] = surf
    return _coach_cache["surf"]


def draw_coach():
    """Белая пешка-тренер над доской и окошко с косвенной подсказкой."""
    if not coach_game:
        return
    t = time.time()
    r = COACH_PAWN.move(0, int(math.sin(t * 2.2) * max(2, cell * 0.02)))
    screen.blit(scaled_piece("classic", "wP", r.w), r.topleft)
    cx, cy = r.x + r.w // 2, r.y + int(r.w * 0.346)
    ex = max(2, int(r.w * 0.06))
    for sx in (-1, 1):
        pygame.draw.circle(screen, (20, 20, 24), (cx + sx * ex, cy - ex // 2), max(2, r.w // 28))
    pygame.draw.arc(screen, (20, 20, 24), pygame.Rect(cx - ex, cy, ex * 2, int(ex * 1.4)),
                    math.pi, 2 * math.pi, max(1, r.w // 45))
    if coach_ui["text"]:
        p = smoothstep((t - coach_ui["t0"]) / 0.25)           # быстро, но плавно
        surf = coach_bubble_surface(T(coach_ui["text"][0], coach_ui["text"][1]))
        surf.set_alpha(int(255 * p))
        screen.blit(surf, (COACH_BUBBLE.x + int((1 - p) * -24), COACH_BUBBLE.y + (r.y - COACH_PAWN.y)))
        tail = [(COACH_BUBBLE.x - 2, COACH_BUBBLE.y + 40), (COACH_BUBBLE.x + 6, COACH_BUBBLE.y + 30),
                (COACH_BUBBLE.x + 6, COACH_BUBBLE.y + 50)]
        if p > 0.6:
            pygame.draw.polygon(screen, (250, 247, 238), tail)


def start_coach_job(ply):
    global coach_job
    clone = clone_for_bot(game)
    job = {"ply": ply, "done": False, "text": None}

    def work():
        try:
            best, score, depth = analyse(clone, 1.2)
            job["text"] = coach_text(clone, best, score)
        except Exception:
            job["text"] = ("Подумай над позицией.", "Think about the position.")
        job["done"] = True
    coach_job = job
    threading.Thread(target=work, daemon=True).start()


def coach_tick():
    if not coach_game or scene != "game":
        return
    ply = len(game.log)
    mine = game.turn == human and not over_now() and not game.promo
    if not mine:
        coach_ui["text"] = None
        coach_ui["ply"] = -1
        return
    if coach_ui["ply"] != ply:
        coach_ui.update(ply=ply, text=None)
        start_coach_job(ply)
    elif coach_job and coach_job["done"] and coach_job["ply"] == ply and coach_ui["text"] is None \
            and coach_job["text"]:
        ru, en = coach_job["text"]
        if not coach_ui["greeted"]:
            coach_ui["greeted"] = True
            ru = "Привет! Я твой тренер. " + ru
            en = "Hi! I'm your coach. " + en
        coach_ui.update(text=(ru, en), t0=time.time())


# ---------- метки ходов в игре с тренером (как в разборе партии) ----------
coach_mk = {"marks": [], "res": {}, "busy": False, "gen": 0, "new": None}
NOTABLE_MARKS = ("brilliant", "great", "inaccuracy", "mistake", "blunder")


def coach_mark_reset():
    coach_mk["gen"] += 1
    coach_mk["marks"] = []
    coach_mk["res"] = {}
    coach_mk["busy"] = False
    coach_mk["new"] = None


def coach_mark_info():
    """Значки у двух последних ходов (обычно: свой ход и ответ бота)."""
    if not coach_game:
        return None
    n = len(game.log)
    marks = coach_mk["marks"]
    out = []
    for k in (n - 2, n - 1):
        if 0 <= k < len(marks) and marks[k]:
            mv = game.log[k]
            out.append(((mv[2], mv[3]), marks[k]))
    return out or None


def coach_mark_tick():
    """Метки ходов считаются в фоне по одному ходу: свой ход тренер оценивает сразу."""
    if not coach_game:
        return
    n = len(game.log)
    marks = coach_mk["marks"]
    if len(marks) > n:                                        # ход отменили
        del marks[n:]
        for k in [k for k in coach_mk["res"] if k > n]:
            del coach_mk["res"][k]
    new = coach_mk["new"]
    if new is not None:
        coach_mk["new"] = None
        k, mark = new
        mine = (k % 2 == 0) == (human == "w")
        if mine and mark in NOTABLE_MARKS and k >= n - 2:
            toast(T(MARKS[mark][2], MARKS[mark][3]), 1.8)
    if coach_mk["busy"] or len(marks) >= n:
        return
    k = len(marks)
    positions = positions_from_game(game)
    mvs = [tuple(m[:5]) for m in game.log]
    sans = [m[5] for m in game.log]
    gen = coach_mk["gen"]
    coach_mk["busy"] = True

    def work():
        mark = None
        try:
            res = coach_mk["res"]

            def run(i, secs):
                best, score, depth = analyse(positions[i], secs)
                return {"best": best, "score": score, "depth": depth}
            if k not in res:
                res[k] = run(k, REVIEW_SECONDS)
            res[k + 1] = run(k + 1, REVIEW_SECONDS)
            book = is_book(sans[:k + 1])
            prev = mvs[k - 1] if k > 0 else None
            mark, hint = judge_move(positions[k], positions[k + 1], res[k], res[k + 1], mvs[k], prev, k,
                                    REVIEW_SECONDS, book)
            if not book:
                candidate = sacrifice_amount(positions[k], positions[k + 1], positions[k].turn) >= SAC_MIN
                if mark in ("inaccuracy", "mistake", "blunder", "brilliant", "great") or (mark is None and candidate):
                    res[k] = run(k, REFINE_SECONDS)
                    res[k + 1] = run(k + 1, REFINE_SECONDS)
                    mark, hint = judge_move(positions[k], positions[k + 1], res[k], res[k + 1], mvs[k], prev, k,
                                            REFINE_SECONDS, False)
        except Exception:
            mark = None
        if coach_mk["gen"] == gen and len(coach_mk["marks"]) == k and len(game.log) > k and game.log[k][5] == sans[k]:
            coach_mk["marks"].append(mark)
            coach_mk["new"] = (k, mark)
        coach_mk["busy"] = False
    threading.Thread(target=work, daemon=True).start()


# ---------- шахматные часы (блиц и рапид) ----------
def fmt_clock(sec):
    s = int(math.ceil(max(0.0, sec)))
    return "%d:%02d" % (s // 60, s % 60)


def clock_rects():
    ch = ROW_H
    cw = int(cell * 1.8)
    if CAP_MODE == "rows":
        return (pygame.Rect(ox + 8 * cell - cw, oy - ch - 8, cw, ch),
                pygame.Rect(ox + 8 * cell - cw, oy + 8 * cell + 8, cw, ch))
    if CAP_MODE == "sides":
        cw = max(40, min(cw, ox - 14))
        return (pygame.Rect(ox + 8 * cell + 8, oy, cw, ch),
                pygame.Rect(ox + 8 * cell + 8, oy + 8 * cell - ch, cw, ch))
    return pygame.Rect(W - cw - 6, 4, cw, ch), pygame.Rect(W - cw - 6, H - ch - 4, cw, ch)


def draw_clocks():
    if not chess_clock["on"]:
        return
    bottom_color = "b" if flip else "w"
    top, bot = clock_rects()
    for rect, col in ((top, opp(bottom_color)), (bot, bottom_color)):
        active = game.turn == col and not over_now()
        pygame.draw.rect(screen, (34, 34, 38), rect, border_radius=10)
        pygame.draw.rect(screen, GOLD if active else (90, 90, 98), rect, 3 if active else 2, border_radius=10)
        img = font_text.render(fmt_clock(chess_clock[col]), True, (235, 60, 60) if chess_clock[col] < 10 else WHITE)
        screen.blit(img, img.get_rect(center=rect.center))


def update_clock():
    global timeout_loser
    now = time.time()
    if chess_clock["on"] and timeout_loser is None and not game.over and scene == "game":
        side = game.turn
        chess_clock[side] = max(0.0, chess_clock[side] - (now - chess_clock["last"]))
        if chess_clock[side] <= 0.0:
            timeout_loser = side
    chess_clock["last"] = now


def record_result(result):
    """Учёт партии против бота: win / loss / draw (один раз за партию)."""
    global stats_done
    if stats_done:
        return
    stats_done = True
    profile["games"] += 1
    if result == "win":
        profile["wins"] += 1
    elif result == "loss":
        profile["losses"] += 1
    save_profile()
    if result == "win" and chal_game is not None:
        chal_reward(chal_game)


def draw_shade(alpha=190):
    shade = pygame.Surface((W, H))
    shade.set_alpha(alpha)
    shade.fill((0, 0, 0))
    screen.blit(shade, (0, 0))


def draw_pause():
    draw_shade()
    btn_registry.clear()
    draw_button_list(pause_buttons())


def draw_confirm():
    draw_game()
    draw_shade()
    btn_registry.clear()
    rect0 = confirm_buttons[0][4]
    if no_elo():
        msg = T("Сдаться? Партия будет проиграна", "Resign? The game will be lost")
    else:
        msg = T("Сдаться? Это поражение (-%d эло)" % ELO_STEP, "Resign? This is a loss (-%d Elo)" % ELO_STEP)
    img = font_text.render(msg, True, WHITE)
    screen.blit(img, img.get_rect(center=(W // 2, rect0.top - int(cell * 0.7))))
    draw_button_list(confirm_buttons)


def moves_geometry():
    done = [m[5] for m in game.log if m[5] is not None]
    rh = int(font_text.get_height() * 1.5)
    top = int(cell * 1.0)
    bottom = btn_back.top - 10
    rows = (len(done) + 1) // 2
    max_scroll = max(0, rows * rh - (bottom - top))
    return done, rh, top, bottom, rows, max_scroll


def draw_moves():
    draw_bg()
    title = font_text.render(T("Ходы", "Moves"), True, TXT)
    screen.blit(title, title.get_rect(center=(W // 2, int(cell * 0.5))))
    done, rh, top, bottom, rows, max_scroll = moves_geometry()
    if not done:
        img = font_text.render(T("Ходов пока нет", "No moves yet"), True, TXT_SUB)
        screen.blit(img, img.get_rect(center=(W // 2, H // 2)))
    screen.set_clip(pygame.Rect(0, top, W, bottom - top))
    for i in range(rows):
        y = top + i * rh - moves_scroll
        if y + rh < top or y > bottom:
            continue
        num = font_text.render(str(i + 1) + ".", True, TXT_DIM)
        screen.blit(num, (int(W * 0.12), y))
        w_img = font_text.render(done[2 * i], True, TXT)
        screen.blit(w_img, (int(W * 0.3), y))
        if 2 * i + 1 < len(done):
            b_img = font_text.render(done[2 * i + 1], True, TXT)
            screen.blit(b_img, (int(W * 0.6), y))
    screen.set_clip(None)
    draw_button(btn_back, T("Назад", "Back"))


def draw_settings():
    draw_bg()
    draw_title(T("Настройки", "Settings"), int(cell * 0.9))
    v = profile["volume"]
    lab = font_text.render(T("Громкость звуков", "Sound volume"), True, TXT)
    screen.blit(lab, lab.get_rect(center=(W // 2, int(cell * 2.0))))
    pygame.draw.rect(screen, (80, 80, 80), (sl_x0, sl_y - 6, sl_x1 - sl_x0, 12), border_radius=6)
    kx = sl_x0 + int(v * (sl_x1 - sl_x0))
    if kx > sl_x0:
        pygame.draw.rect(screen, GOLD, (sl_x0, sl_y - 6, kx - sl_x0, 12), border_radius=6)
    pygame.draw.circle(screen, WHITE, (kx, sl_y), int(cell * 0.26))
    pygame.draw.circle(screen, GOLD, (kx, sl_y), int(cell * 0.26), 3)
    pct = font_text.render("%d%%" % int(round(v * 100)), True, TXT)
    screen.blit(pct, pct.get_rect(center=(W // 2, int(cell * 3.8))))
    lab2 = font_text.render(T("Язык", "Language"), True, TXT)
    screen.blit(lab2, lab2.get_rect(center=(W // 2, int(cell * 4.9))))
    for rect, code, name in ((lang_ru_rect, "ru", "Русский"), (lang_en_rect, "en", "English")):
        rect = button_face(rect, 14)
        if LANG == code:
            pygame.draw.rect(screen, GOLD, rect, 4, border_radius=14)
        if code == "ru" and not RU_AVAILABLE:
            img = font_text.render("Russian", True, (140, 140, 140))
        else:
            img = font_text.render(name, True, WHITE)
        screen.blit(img, img.get_rect(center=rect.center))
    draw_button(btn_back, T("Назад", "Back"))


def draw_nick():
    draw_bg()
    draw_button(nick_cancel, T("Отмена", "Cancel"))
    draw_button(nick_ok, T("Готово", "Done"))
    if nick_first:
        t = font_text.render(T("Введите имя", "Enter your name"), True, TXT)
        screen.blit(t, t.get_rect(center=(W // 2, nick_ok.centery)))
    base, border = (62, 60, 56), GOLD
    k = 1.0 - (time.time() - nick_flash_t) / 0.7          # красная вспышка и затухание
    width = 2
    if k > 0:
        base = lerp(base, (190, 40, 40), min(1.0, k))
        border = lerp(GOLD, (255, 70, 70), min(1.0, k))
        width = 5
    pygame.draw.rect(screen, base, nick_field, border_radius=14)
    pygame.draw.rect(screen, border, nick_field, width, border_radius=14)
    if nick_buf:
        cursor = "|" if int(time.time() * 2) % 2 == 0 else " "
        img = font_text.render(nick_buf + cursor, True, WHITE)
    else:
        img = font_text.render(T("Введите ник", "Enter nickname"), True, (150, 150, 150))
    screen.blit(img, img.get_rect(center=nick_field.center))
    warn = GOLD if TXT == WHITE else (170, 90, 0)
    hint = font_small.render(T("Максимум %d символов" % NICK_MAX, "Maximum %d characters" % NICK_MAX),
                             True, warn)
    screen.blit(hint, hint.get_rect(center=(W // 2, nick_field.bottom + int(cell * 0.25))))
    for rect, label, action in kb_keys():
        active = action[0] == "shift" and kb_shift
        rect = button_face(rect, 10, GOLD if active else BTN)
        img = font_text.render(label, True, (20, 20, 20) if active else WHITE)
        screen.blit(img, img.get_rect(center=rect.center))


def draw_toast():
    if scene in ("intro", "loading"):
        return
    if time.time() < toast_until and toast_text:
        img = font_text.render(toast_text, True, WHITE)
        box = img.get_rect(center=(W // 2, H // 2)).inflate(40, 24)
        box = box.clamp(pygame.Rect(0, 0, W, H))
        pygame.draw.rect(screen, (20, 20, 20), box, border_radius=14)
        pygame.draw.rect(screen, GOLD, box, 2, border_radius=14)
        screen.blit(img, img.get_rect(center=box.center))


def render():
    draw_scene()
    draw_toast()
    draw_banner()
    draw_locked_msg()
    apply_transition()
    pygame.display.flip()


# ---------- действия ----------
def go_menu():
    global scene
    build_main()
    scene = "menu"


def start_game(level, side, rated=False, star=None, coach=False, tc=None, chal=None):
    global scene, bot_level, human, flip, selected, moves, stats_done, star_game
    global rated_game, rated_settled, rated_delta, bot_job, thinking, review_job
    global coach_game, coach_job, timeout_loser, chal_game
    bot_level = level
    human = side if level else "w"
    flip = (side == "b")
    rated_game = rated
    star_game = star
    chal_game = chal
    coach_game = coach
    coach_job = None
    coach_mark_reset()
    coach_ui.update(text=None, ply=-1, greeted=False)
    timeout_loser = None
    if tc:
        chess_clock.update(on=True, w=float(tc), b=float(tc), last=time.time())
    else:
        chess_clock["on"] = False
    rated_settled = False
    rated_delta = 0
    stats_done = False
    bot_job = None
    thinking = False
    anim_clear()
    if review_job is not None:
        review_job["cancel"] = True
        review_job = None
    game.reset()
    selected, moves = None, []
    scene = "game"


def start_rated(tc=None):
    side = random.choice("wb")
    start_game(stars_for_elo(profile["elo"]), side, rated=True,
               tc=TIME_CONTROLS[tc] if tc else None)
    profile["rated_pending"] = True      # если выйти из приложения, партия засчитается как поражение
    save_profile()


def finish_rated(nominal):
    """Применяет результат к эло. Возвращает реальное изменение.
    В играх со звёздами эло не меняется."""
    global rated_settled, rated_delta
    if no_elo():
        rated_settled = True
        rated_delta = 0
        return 0
    old = profile["elo"]
    profile["elo"] = new_elo(old, nominal)
    profile["rated_pending"] = False
    rated_settled = True
    rated_delta = profile["elo"] - old
    save_profile()
    return rated_delta


def settle_rated():
    if game.mate:
        nominal = ELO_STEP if opp(game.turn) == human else -ELO_STEP
    elif timeout_loser is not None:
        nominal = ELO_STEP if timeout_loser != human else -ELO_STEP
    else:
        nominal = 0
    d = finish_rated(nominal)
    if not no_elo():
        toast(T("Эло: ", "Elo: ") + delta_text(d) + "  ->  " + str(profile["elo"]), 3.5)


def resign_now():
    d = finish_rated(-ELO_STEP)
    record_result("loss")
    go_menu()
    if no_elo():
        toast(T("Вы сдались", "You resigned"), 3.0)
    else:
        toast(T("Вы сдались. Эло: ", "You resigned. Elo: ") + delta_text(d)
              + "  ->  " + str(profile["elo"]), 3.5)


def do_undo():
    anim_clear()
    if bot_level:
        n = 1 if game.turn != human else 2
    else:
        n = 1
    if len(game.history) >= n:
        for _ in range(n):
            game.undo()


def start_bot():
    """Запускает бота в отдельном потоке, чтобы интерфейс не зависал."""
    global bot_job
    clone = clone_for_bot(game)
    level = bot_level
    star = star_game
    chal = chal_game
    cap = None
    if chess_clock["on"]:                            # бот укладывается в своё время
        cap = max(0.4, chess_clock[opp(human)] / 25.0)
    job = {"result": None, "done": False}

    def work():
        t0 = time.time()
        try:
            if star:
                mv, delay = bot_choose_star(clone, star)
                rest = delay - (time.time() - t0)      # выдерживаем темп игрока
                if rest > 0:
                    time.sleep(rest)
                job["result"] = mv
            elif chal is not None:
                cfg = CHAL_BOTS[chal]
                job["result"] = bot_choose_flavor(clone, cfg["level"], cfg["style"], cfg["flavor"], cap)
            else:
                job["result"] = bot_choose(clone, level, None, cap)
        except Exception:
            job["result"] = fallback_move(clone)
        job["done"] = True

    bot_job = job
    threading.Thread(target=work, daemon=True).start()


def open_nick(first=False):
    global scene, nick_buf, kb_layout, kb_shift, nick_first
    nick_buf = profile["nick"]
    kb_shift = (nick_buf == "")
    kb_layout = "ru" if (LANG == "ru" and RU_AVAILABLE) else "en"
    nick_first = first
    scene = "nick"


def nick_type(text):
    global nick_buf, kb_shift
    for ch in text:
        if ch.isalnum() or ch in " -_":
            if len(nick_buf) >= NICK_MAX:
                nick_flash()
                break
            nick_buf += ch
            kb_shift = False


def nick_action(action):
    global nick_buf, kb_layout, kb_shift, scene
    kind, val = action
    if kind == "char":
        if len(nick_buf) < NICK_MAX:
            nick_buf += val
            kb_shift = False
        else:
            nick_flash()
    elif kind == "space":
        if len(nick_buf) >= NICK_MAX:
            nick_flash()
        elif nick_buf and not nick_buf.endswith(" "):
            nick_buf += " "
    elif kind == "back":
        nick_buf = nick_buf[:-1]
        if not nick_buf:
            kb_shift = True
    elif kind == "shift":
        kb_shift = not kb_shift
    elif kind == "lang":
        kb_layout = "en" if kb_layout == "ru" else "ru"


def set_volume_from_x(x):
    v = (x - sl_x0) / float(sl_x1 - sl_x0)
    profile["volume"] = round(min(1.0, max(0.0, v)), 2)
    apply_volume()


def on_click(pos):
    global scene, selected, moves, moves_scroll, settings_back, play_mode
    global pending_level, LANG, dragging_slider, rv_idx
    if scene in ("intro", "loading"):
        return
    if cos_click(pos) or stars_click(pos) or chal_click(pos):
        return
    if scene == "menu":
        if chip_rect_cache.collidepoint(pos):
            scene = "profile"
            return
        if pill_rect.collidepoint(pos):
            open_nick()
            return
        key = hit_button(main_buttons, pos)
        if key == "load":
            load_game()
        elif key == "play":
            scene = "play"
        elif key == "cosmetics":
            scene = "cosmetics"
        elif key == "challenges":
            scene = "challenges"
        elif key == "settings":
            settings_back = "menu"
            scene = "settings"
        return
    if scene == "play":
        key = hit_button(play_buttons, pos)
        if key == "bots":
            play_mode = "bot"
            scene = "bots"
        elif key == "pvp":
            play_mode = "pvp"
            scene = "color"
        elif key == "rated":
            start_rated()
        elif key == "stars":
            scene = "stars"
        elif key == "coach":
            play_mode = "coach"
            scene = "bots"
        elif key == "blitz":
            start_rated("blitz")
        elif key == "rapid":
            start_rated("rapid")
        elif key == "back":
            go_menu()
        return
    if scene == "bots":
        key = hit_button(bot_buttons, pos)
        if key == "back":
            scene = "play"
        elif key is not None:
            pending_level = key
            scene = "color"
        return
    if scene == "color":
        key = hit_button(color_buttons, pos)
        if key == "back":
            scene = "bots" if play_mode in ("bot", "coach") else "play"
        elif key is not None:
            side = random.choice("wb") if key == "r" else key
            if play_mode == "coach":
                start_game(pending_level, side, coach=True)
            else:
                start_game(pending_level if play_mode == "bot" else None, side)
        return
    if scene == "settings":
        if slider_hit.collidepoint(pos):
            dragging_slider = True
            set_volume_from_x(pos[0])
        elif lang_ru_rect.collidepoint(pos):
            if RU_AVAILABLE:
                LANG = "ru"
                profile["lang"] = "ru"
                save_profile()
            else:
                toast("Russian font is not available on this device")
        elif lang_en_rect.collidepoint(pos):
            LANG = "en"
            profile["lang"] = "en"
            save_profile()
        elif btn_back.collidepoint(pos):
            if settings_back == "menu":
                go_menu()
            else:
                scene = settings_back
        return
    if scene == "nick":
        if nick_cancel.collidepoint(pos):
            profile["welcomed"] = True
            save_profile()
            go_menu()
        elif nick_ok.collidepoint(pos):
            profile["nick"] = nick_buf.strip()[:NICK_MAX]
            profile["welcomed"] = True
            save_profile()
            go_menu()
        else:
            for rect, label, action in kb_keys():
                if rect.collidepoint(pos):
                    nick_action(action)
                    break
        return
    if scene == "pause":
        key = hit_button(pause_buttons(), pos)
        if key == "resume":
            scene = "game"
        elif key == "save":
            save_game()
        elif key == "settings":
            settings_back = "pause"
            scene = "settings"
        elif key == "restart":
            start_game(bot_level, human if bot_level else ("b" if flip else "w"))
        elif key == "menu":
            go_menu()
        elif key is None:
            scene = "game"      # касание вне кнопок закрывает меню
        return
    if scene == "confirm":
        key = hit_button(confirm_buttons, pos)
        if key == "yes":
            resign_now()
        elif key == "no":
            scene = "game"
        return
    if scene == "moves":
        if btn_back.collidepoint(pos):
            scene = "game"
        return
    if scene == "review":
        key = hit_button(rv_buttons, pos)
        anim_clear()
        n = len(review_job["moves"])
        if key == "first":
            rv_idx = 0
        elif key == "prev":
            rv_idx = max(0, rv_idx - 1)
        elif key == "next":
            if rv_idx < n:
                start_move_anim(review_job["positions"][rv_idx].board, review_job["moves"][rv_idx])
                rv_idx += 1
                play_review_step(rv_idx)
        elif key == "last":
            if rv_idx < n:
                rv_idx = n
                play_review_step(rv_idx)
        elif key == "back":
            scene = "game"
        return

    # ---- сцена игры ----
    if game.promo:
        for t, rect in promo_rects.items():
            if rect.collidepoint(pos):
                game.choose_promo(t)
                selected, moves = None, []
        return
    btns = game_buttons()
    if btns["menu"].collidepoint(pos):
        scene = "pause"
        return
    if btns["moves"].collidepoint(pos):
        scene = "moves"
        moves_scroll = moves_geometry()[5]
        return
    if "review" in btns and btns["review"].collidepoint(pos):
        open_review()
        return
    if btns["third"].collidepoint(pos):
        if rated_game:
            if rated_settled:
                go_menu()
            else:
                scene = "confirm"
        elif not thinking:
            do_undo()
            selected, moves = None, []
        return
    if over_now():
        return
    if bot_level and game.turn != human:
        return
    if pos[0] < ox or pos[1] < oy:
        selected, moves = None, []
        return
    sc = (pos[0] - ox) // cell
    sr = (pos[1] - oy) // cell
    if not inside(sr, sc):
        selected, moves = None, []
        return
    r, c = to_screen(sr, sc)
    if selected and (r, c) in moves:
        before = [row[:] for row in game.board]
        game.move(selected[0], selected[1], r, c)
        start_move_anim(before, (selected[0], selected[1], r, c))
        selected, moves = None, []
    else:
        p = game.board[r][c]
        if p and p[0] == game.turn:
            selected = (r, c)
            moves = game.legal(r, c)
        else:
            selected, moves = None, []


# ---------- запуск ----------
if profile["rated_pending"]:
    # прошлая рейтинговая партия не была закончена (приложение закрыли) - засчитываем поражение
    profile["elo"] = new_elo(profile["elo"], -ELO_STEP)
    profile["rated_pending"] = False
    save_profile()
    toast(T("Рейтинговая партия не завершена: -%d эло" % ELO_STEP,
            "Unfinished rated game: -%d Elo" % ELO_STEP), 4.5)

TEXTINPUT = getattr(pygame, "TEXTINPUT", None)
scene_t0 = time.time()

def wait_foreground():
    """Android: пока приложение свёрнуто - ждём возвращения, иначе экран может пропасть."""
    fg = getattr(pygame, "APP_DIDENTERFOREGROUND", None)
    if fg is None:
        return
    for _ in range(7200):                                   # но не дольше часа
        ev = pygame.event.wait(500)
        if ev.type in (fg, pygame.QUIT):
            break


BG_EVENT = getattr(pygame, "APP_WILLENTERBACKGROUND", None)

running = True
while running:
    for e in pygame.event.get():
        if BG_EVENT is not None and e.type == BG_EVENT:
            wait_foreground()
        elif e.type == pygame.QUIT:
            running = False
        elif e.type == pygame.MOUSEBUTTONDOWN:
            handle_press(e.pos)
        elif e.type == pygame.MOUSEBUTTONUP:
            press["held"] = False
            if dragging_slider:
                dragging_slider = False
                save_profile()
                play_event("capture")
        elif e.type == pygame.MOUSEMOTION:
            if scene == "moves" and e.buttons[0]:
                moves_scroll = max(0, min(moves_geometry()[5], moves_scroll - e.rel[1]))
            elif scene == "settings" and dragging_slider:
                set_volume_from_x(e.pos[0])
        elif TEXTINPUT is not None and e.type == TEXTINPUT and scene == "nick":
            nick_type(e.text)
        elif e.type == pygame.KEYDOWN and scene == "nick":
            if e.key == pygame.K_BACKSPACE:
                nick_action(("back", None))
            elif e.key == pygame.K_RETURN:
                profile["nick"] = nick_buf.strip()[:NICK_MAX]
                profile["welcomed"] = True
                save_profile()
                go_menu()

    # ход бота (в отдельном потоке)
    if scene == "game" and bot_level and not over_now() and not game.promo \
            and game.turn != human:
        if bot_job is None:
            start_bot()
        elif bot_job["done"]:
            mv = bot_job["result"]
            bot_job = None
            if mv:
                before = [row[:] for row in game.board]
                game.move(*mv)
                start_move_anim(before, mv)
                if game.promo:
                    game.choose_promo("Q")
            selected, moves = None, []
    thinking = bot_job is not None

    update_clock()
    coach_tick()
    coach_mark_tick()
    # итог рейтинговой партии
    if scene == "game" and rated_game and not rated_settled and over_now():
        settle_rated()
    # статистика: партии против бота
    if scene == "game" and bot_level and over_now() and not stats_done:
        if game.mate:
            record_result("win" if opp(game.turn) == human else "loss")
        elif timeout_loser is not None:
            record_result("loss" if timeout_loser == human else "win")
        else:
            record_result("draw")

    while game.sound_queue:
        play_event(game.sound_queue.pop(0))
    tick_scenes()
    if pending_welcome and scene == "menu" and trans["phase"] is None:
        pending_welcome = False
        open_nick(True)
    render()
    clock.tick(30)

pygame.quit()
sys.exit()
