from urllib.parse import quote
from pyscript import document, when, fetch
import copy
import math
import random
from js import setInterval
from pyodide.ffi import create_proxy

# =========================
# 画面の取得
# =========================
canvas = document.getElementById("game_canvas")
ctx = canvas.getContext("2d")

# 完成図用Canvas
answer_canvas = document.getElementById(
    "answer_canvas"
)

answer_ctx = answer_canvas.getContext("2d")


# =========================
# 碁盤の設定
# =========================
COLS = 4
ROWS = 4
CELL = 100

WIDTH = COLS * CELL
HEIGHT = ROWS * CELL

# =========================
# ゲームデータ
# =========================
board = []
pieces = []
answer_board = []

grid_visible = True
grid_color = "#000000"
grid_width = 1

image_cache = {}

# 選択中のピース
selected_piece = None

game_over = False

initial_pieces = []


# =========================
# 回転レベル設定
# =========================
LEVEL = 0

ROTATE_SETTING = {
    0: {"rate": 0.0, "angles": []},
    1: {"rate": 0.2, "angles": [90]},
    2: {"rate": 0.4, "angles": [90, 180]},
    3: {"rate": 0.6, "angles": [90, 180, 270]},
}

# =========================
# ヒント設定
# =========================
hint_level = 0

hint_piece = None

hint_cell = None


# =========================
# 画像読み込み
# =========================
async def load_image(path):
    
    if path in image_cache:
        return image_cache[path]

    img = document.createElement("img")

    img.src = quote(path, safe="/")

    try:

        await img.decode()

        image_cache[path] = img

        return img

    except Exception:

        print("画像が見つかりません:", path)

        return None


# =========================
# 碁盤の描画
# =========================
def draw_board():

    ctx.fillStyle = "#505050"

    ctx.fillRect(0, 0, WIDTH, HEIGHT)

    if board:

        for y in range(ROWS):

            for x in range(COLS):

                tile = board[y][x]

                if tile and tile.get("image_name"):

                    folder = tile.get("folder", "")
                    name = tile["image_name"]

                    path = f"images/{folder}/{name}"

                    img = image_cache.get(path)

                    if img is not None:

                        ctx.drawImage(
                            img,
                            x * CELL,
                            y * CELL,
                            CELL,
                            CELL
                        )
# =========================
# ピースの描画
# =========================
def draw_pieces():

    # 駒サイズをセルの80％にする
    size = int(CELL * 0.8)

    # セルの中央に配置するための余白
    offset = (CELL - size) / 2

    for p in pieces:

        folder = p["folder"]
        name = p["image_name"]

        path = f"player/{folder}/{name}"

        img = image_cache.get(path)

        if img is not None:

            x = p["x"] * CELL + offset
            y = p["y"] * CELL + offset

            ctx.drawImage(
                img,
                x,
                y,
                size,
                size
            )



# =========================
# 格子線の描画
# =========================
def draw_grid():

    if not grid_visible:
        return

    ctx.strokeStyle = grid_color
    ctx.lineWidth = grid_width

    for y in range(ROWS):

        for x in range(COLS):

            ctx.strokeRect(
                x * CELL,
                y * CELL,
                CELL,
                CELL
            )

# =========================
# 現在の手番の駒を強調表示
# =========================
def draw_turn_pieces():

    if game_over:
        return

    # 駒を選択中は赤色枠を描かない
    if selected_piece is not None:
        return

    ctx.save()

    # 枠線の明るさを切り替える
    ctx.globalAlpha = (
        1.0 if turn_frame_bright else 0.25
    )


    #ctx.strokeStyle = "#00efff"
    #ctx.strokeStyle = "#7fff00"
    ctx.strokeStyle = "#ff3333"
    #ctx.lineWidth = max(4, CELL * 0.06)
    ctx.lineWidth = max(3, CELL * 0.035)

    margin = CELL * 0.05

    for p in pieces:

        # 現在の手番の駒だけを表示
        if p.get("team") != current_turn:
            continue

        # 選択中の駒は黄色枠を優先
        if p is selected_piece:
            continue

        x = p["x"] * CELL
        y = p["y"] * CELL

        ctx.strokeRect(
            x + margin,
            y + margin,
            CELL - margin * 2,
            CELL - margin * 2
        )

    ctx.restore()


def draw_game():

    draw_board()
    draw_pieces()
    draw_grid()
    draw_turn_pieces()
    draw_selected_piece()
    draw_hint_piece()

    # 完成図の描画
    if answer_board and hint_level >= 1:
        draw_answer_board()

# =========================
# 手番枠の点滅処理
# =========================
def blink_turn_frame():

    global turn_frame_bright

    if game_over or map_loading or not pieces:
        return

    # 駒を選択中は点滅を停止
    if selected_piece is not None:

        turn_frame_bright = True

        return

    turn_frame_bright = not turn_frame_bright

    draw_game()


# =========================
# クリア・勝利判定
# =========================
def check_win():

    if not answer_board:
        return None

    if len(answer_board) != ROWS:
        return None

    if any(len(row) != COLS for row in answer_board):
        return None

    # 各チームの目標地点数
    target_count = {
        "ally": 0,
        "enemy": 0
    }

    # 各チームの目標到達数
    correct_count = {
        "ally": 0,
        "enemy": 0
    }

    for y in range(ROWS):

        for x in range(COLS):

            answer = answer_board[y][x]

            if not answer:
                continue

            team = answer.get("team")

            if team not in ("ally", "enemy"):
                continue

            target_count[team] += 1

            piece = get_piece_at(x, y)

            if piece is not None:

                if piece.get("team") == team:

                    correct_count[team] += 1

    # =========================
    # 各チームの目標達成確認
    # =========================
    ally_clear = (
        target_count["ally"] > 0
        and
        correct_count["ally"] == target_count["ally"]
    )

    enemy_clear = (
        target_count["enemy"] > 0
        and
        correct_count["enemy"] == target_count["enemy"]
    )

    # =========================
    # 一人用パズルモード
    # =========================
    if GAME_MODE == "solo":

        if ally_clear and enemy_clear:

            return "clear"

    # =========================
    # 二人対戦モード
    # =========================
    elif GAME_MODE == "versus":

        if ally_clear:
            return "ally"

        if enemy_clear:
            return "enemy"

    # ゲーム継続
    return None

# =========================
# 自己ベストの保存
# =========================
def save_best_moves():

    from js import window

    # 二人対戦では保存しない
    if GAME_MODE != "solo":
        return None

    # 問題が読み込まれていない
    if not current_map_filename:
        return None

    # 問題別・移動方式別・難易度別の保存名
    key = (
        f"POSITION_TRADE:"
        f"{current_map_filename}:"
        f"{MOVE_MODE}:"
        f"{MOVE_LEVEL}"
    )

    try:

        storage = window.localStorage

        saved = storage.getItem(key)

        try:
            best = int(saved)

        except (TypeError, ValueError):
            best = move_count

        # 自己ベスト更新
        if move_count < best:

            best = move_count

        storage.setItem(key, str(best))

        return best

    except Exception as e:

        print("自己ベスト保存エラー:", e)

        return None

# =========================
# クリア・勝利ポップアップ
# =========================
def show_win_popup(winner):

    title = document.getElementById("win_title")
    moves = document.getElementById("win_moves")
    best_text = document.getElementById("win_best")

    # 今回の移動手数
    moves.textContent = f"今回の手数：{move_count}手"

    # =========================
    # 一人用パズルモード
    # =========================
    if GAME_MODE == "solo":

        title.textContent = "クリア！"

        best_text.hidden = False

        best = save_best_moves()

        if best is None:

            best_text.textContent = (
                "自己ベスト：保存できません"
            )

        else:

            best_text.textContent = (
                f"自己ベスト：{best}手"
            )

    # =========================
    # 二人対戦モード
    # =========================
    elif GAME_MODE == "versus":

        if winner == "ally":

            title.textContent = "プレイヤーAの勝利！"

        elif winner == "enemy":

            title.textContent = "プレイヤーBの勝利！"

        # 自己ベストを非表示
        best_text.hidden = True

    # ポップアップ表示
    document.getElementById(
        "win_popup"
    ).showModal()


# =========================
# 手番表示
# =========================
def update_turn_display():

    message = document.getElementById(
        "turn_message"
    )

    if game_over:
        message.textContent = "ゲーム終了"

    elif current_turn == "ally":
        message.textContent = "プレイヤーAの手番です"

    else:
        message.textContent = "プレイヤーBの手番です"

# =========================
# クリアポップアップを閉じる
# =========================
@when("click", "#win_close_button")
def close_win_popup(event):

    document.getElementById(
        "win_popup"
    ).close()


# =========================
# 碁盤クリック・タップ処理
# =========================
@when("click", "#game_canvas")
def handle_click(event):

    global selected_piece
    global game_over
    global move_count
    global current_turn

    if game_over:
        return

    rect = canvas.getBoundingClientRect()

    if rect.width <= 0 or rect.height <= 0:
        return

    # スマートフォンの表示倍率にも対応
    mx = (event.clientX - rect.left) * canvas.width / rect.width
    my = (event.clientY - rect.top) * canvas.height / rect.height

    gx = int(mx // CELL)
    gy = int(my // CELL)

    # 盤面範囲の確認
    if not (0 <= gx < COLS and 0 <= gy < ROWS):
        return

    target = get_piece_at(gx, gy)

    message = document.getElementById(
        "game_message"
    )

    # =========================
    # 手番の確認
    # =========================
    if target is not None:

        if target["team"] != current_turn:

            message.textContent = (
                "今はその駒を移動できません"
            )

            return

    # =========================
    # 1回目：ピース選択
    # =========================
    if selected_piece is None:

        if target is not None:

            selected_piece = target

            message.textContent = (
                "移動先を選択してください"
            )

    # =========================
    # 同じピースなら選択解除
    # =========================
    elif target is selected_piece:

        selected_piece = None

        message.textContent = (
            "選択を解除しました"
        )

    # =========================
    # 別のピースを選択
    # =========================
    elif target is not None:

        selected_piece = target

        message.textContent = (
            "移動先を選択してください"
        )

    # =========================
    # 空きマスへの移動
    # =========================
    else:

        if can_move_to(selected_piece, gx, gy):

            selected_piece["x"] = gx
            selected_piece["y"] = gy

            # 移動手数を加算
            move_count += 1
            update_move_count()

            selected_piece = None

            # =========================
            # クリア・勝利判定
            # =========================
            winner = check_win()

            if winner:

                game_over = True

                if winner == "clear":

                    message.textContent = "パズルクリア！"

                elif winner == "ally":

                    message.textContent = "プレイヤーA側の勝ち！"

                elif winner == "enemy":

                    message.textContent = "プレイヤーBの勝ち！"

            else:

                # =========================
                # 手番交代
                # =========================
                if current_turn == "ally":

                    current_turn = "enemy"

                else:

                    current_turn = "ally"

                message.textContent = (
                    "次の駒を選択してください"
                )

        else:

            message.textContent = (
                "そのマスには移動できません"
            )

    update_turn_display()

    draw_game()

    if game_over:

        show_win_popup(winner)



# =========================
# 問題読込
# =========================
@when("click", "#load_button")
async def load_map(event):
    global selected_piece
    global COLS, ROWS, CELL
    global WIDTH, HEIGHT
    global board, pieces, answer_board
    global grid_visible, grid_color, grid_width
    global game_over
    global initial_pieces
    global hint_level, hint_piece, hint_cell
    global MOVE_MODE
    global move_count   
    global current_map_filename
    global current_turn
    global MOVE_LEVEL
    global map_loading

    message = document.getElementById(
        "game_message"
    )

    filename = document.getElementById(
        "map_select"
    ).value

    if not filename:

        message.textContent = "問題を選択してください"

        return
    map_loading = True
    try:

        response = await fetch(
            "maps/" + quote(filename, safe=""),
            cache="no-store"
        )

        if not response.ok:

            raise Exception("問題が見つかりません")

        data = await response.json()

        # 問題ファイルの難易度を取得
        MOVE_LEVEL = int(data.get("move_level", 0))
        update_level_display()

        # 難易度選択欄に反映
        document.getElementById(
            "level_select"
        ).value = str(MOVE_LEVEL)


        COLS = data["cols"]
        ROWS = data["rows"]
        CELL = data["cell"]

        # 移動方式の読み込み
        MOVE_MODE = data.get("move_mode", "one")

        update_move_buttons()


        board = data["board"]
        pieces = data["pieces"]

    
        for p in pieces:
            p["angle"] = 0


        # 初期状態を保存
        initial_pieces = copy.deepcopy(pieces)   

        selected_piece = None
        game_over = False

        move_count = 0
        current_map_filename = ""
        update_move_count()

        answer_board = data["answer_board"]

        grid_visible = data.get("grid_visible", True)

        r, g, b = data.get("grid_color", [0, 0, 0])

        grid_color = f"rgb({r},{g},{b})"

        grid_width = data.get("grid_width", 1)

        # 碁盤サイズ変更
        WIDTH = COLS * CELL
        HEIGHT = ROWS * CELL

        canvas.width = WIDTH
        canvas.height = HEIGHT

        # タイル画像読み込み
        for row in board:

            for tile in row:

                if tile and tile.get("image_name"):

                    folder = tile.get("folder", "")
                    name = tile["image_name"]

                    await load_image(
                        f"images/{folder}/{name}"
                    )

        # ピース画像読み込み
        for p in pieces:

            folder = p["folder"]
            name = p["image_name"]

            await load_image(
                f"player/{folder}/{name}"
            )

        # 完成図の画像読み込み
        for row in answer_board:

            for p in row:

                if p:

                    folder = p["folder"]
                    name = p["image_name"]

                    await load_image(
                        f"player/{folder}/{name}"
                    )

        # 問題読込時に完成図を表示
        document.getElementById(
            "answer_area"
        ).hidden = False

        hint_level = 1
        hint_piece = None
        hint_cell = None

        draw_answer_board()

        current_map_filename = filename

        # 味方の手番から開始
        current_turn = "ally"
        update_turn_display()

        draw_game()

        message.textContent = "問題読込完了"

    except Exception as e:

        message.textContent = f"読込エラー：{e}"

    except Exception as e:

        message.textContent = f"読込エラー：{e}"

    finally:

        map_loading = False



# =========================
# 問題一覧の読み込み
# =========================
async def load_map_list():
 
    response = await fetch(
        "maps/map_list.json",
        cache="no-store"
    )

    if not response.ok:

        document.getElementById(
            "game_message"
        ).textContent = "問題一覧が見つかりません"

        return

    files = await response.json()

    select = document.getElementById(
        "map_select"
    )

    select.textContent = ""

    for filename in files:

        option = document.createElement("option")

        option.value = filename

        option.textContent = filename.removesuffix(
            ".json"
        )

        select.appendChild(option)

# =========================
# 指定座標のピース取得
# =========================
def get_piece_at(x, y):

    for p in pieces:

        if p["x"] == x and p["y"] == y:

            return p

    return None


# =========================
# スライド移動可能判定
# =========================
MOVE_MODE = "one"
move_count = 0

# 難易度の初期設定
MOVE_LEVEL = 0

# ゲームモード（今回追加）
GAME_MODE = "solo"

# 現在の手番
current_turn = "ally"

# 手番枠の点滅状態
turn_frame_bright = True

# 問題読込中の判定
map_loading = False


# =========================
# 駒の飛び越し判定
# =========================
def can_jump_pieces(x, y, nx, ny, diagonal_mode):

    dx = nx - x
    dy = ny - y

    if dx == 0 and dy == 0:
        return False

    # 斜め方向の確認
    if dx != 0 and dy != 0:

        if not diagonal_mode:
            return False

        if abs(dx) != abs(dy):
            return False

    step_x = (dx > 0) - (dx < 0)
    step_y = (dy > 0) - (dy < 0)

    cx = x + step_x
    cy = y + step_y

    # 盤面範囲の確認
    if not (0 <= cx < COLS and 0 <= cy < ROWS):
        return False

    # 隣に駒がなければ飛び越し不可
    if get_piece_at(cx, cy) is None:
        return False

    while 0 <= cx < COLS and 0 <= cy < ROWS:

        # 壁は飛び越せない
        if board[cy][cx].get("walk", 1) == 0:
            return False

        # 最初の空きマスに着地
        if get_piece_at(cx, cy) is None:

            return cx == nx and cy == ny

        cx += step_x
        cy += step_y

    return False


# =========================
# 駒の移動判定
# =========================
def can_move_to(piece, nx, ny):

    x = piece["x"]
    y = piece["y"]

    dx = nx - x
    dy = ny - y

    # 盤面範囲外は禁止
    if not (0 <= nx < COLS and 0 <= ny < ROWS):
        return False

    # 同じ場所は禁止
    if dx == 0 and dy == 0:
        return False

    # 通行禁止マス
    if board[ny][nx].get("walk", 1) == 0:
        return False

    # 移動先に駒がある
    if get_piece_at(nx, ny) is not None:
        return False

    # =========================
    # 難易度設定
    # =========================
    diagonal_mode = MOVE_LEVEL in (0, 1)
    jump_mode = MOVE_LEVEL in (0, 2)

    # 斜め方向の確認
    if dx != 0 and dy != 0:

        if not diagonal_mode:
            return False

        if abs(dx) != abs(dy):
            return False

    # 上下左右1マス
    if abs(dx) + abs(dy) == 1:
        return True

    # 斜め1マス
    if diagonal_mode:

        if abs(dx) == 1 and abs(dy) == 1:
            return True

    # =========================
    # 駒の飛び越し
    # =========================
    if jump_mode:

        if can_jump_pieces(
            x, y, nx, ny, diagonal_mode
        ):
            return True

    # 1コマずつの場合
    if MOVE_MODE != "straight":
        return False

    # =========================
    # 直線移動
    # =========================
    step_x = (dx > 0) - (dx < 0)
    step_y = (dy > 0) - (dy < 0)

    cx = x + step_x
    cy = y + step_y

    # 移動経路の確認
    while (cx, cy) != (nx, ny):

        if board[cy][cx].get("walk", 1) == 0:
            return False

        if get_piece_at(cx, cy) is not None:
            return False

        cx += step_x
        cy += step_y

    return True



# =========================
# 移動手数の表示
# =========================
def update_move_count():

    document.getElementById(
        "move_count"
    ).textContent = f"移動手数：{move_count}手"


# =========================
# 選択した駒の黄色枠
# =========================
def draw_selected_piece():

    if selected_piece is None:
        return

    # 駒サイズ
    size = int(CELL * 0.8)

    # セルの中央に配置
    offset = (CELL - size) / 2

    x = selected_piece["x"] * CELL + offset
    y = selected_piece["y"] * CELL + offset

    # 黄色枠
    ctx.strokeStyle = "#ffff00"
    ctx.lineWidth = 5

    ctx.strokeRect(
        x,
        y,
        size,
        size
    )


# =========================
# リスタート
# =========================
@when("click", "#reset_button")
def restart_game(event):
    global hint_piece, hint_cell
    global pieces
    global selected_piece
    global game_over
    global move_count
    global current_turn

    if not initial_pieces:
        return

    pieces = copy.deepcopy(initial_pieces)

    hint_piece = None
    hint_cell = None

    if hint_level >= 1:
        draw_answer_board()    

    selected_piece = None

    game_over = False

    move_count = 0
    update_move_count()   

    document.getElementById(
        "game_message"
    ).textContent = "最初からスタート"

    # 最初の手番に戻す
    current_turn = "ally"
    update_turn_display()

    draw_game()


# =========================
# 難易度の移動条件表示
# =========================
def update_level_display():

    diagonal_mode = MOVE_LEVEL in (0, 1)
    jump_mode = MOVE_LEVEL in (0, 2)

    diagonal = document.getElementById(
        "diagonal_info"
    )

    jump = document.getElementById(
        "jump_info"
    )

    # 斜め移動の表示
    if diagonal_mode:

        diagonal.textContent = "斜め：○"
        diagonal.style.color = "#7fff00"

    else:

        diagonal.textContent = "斜め：×"
        diagonal.style.color = "#ff8888"

    # 飛び越しの表示
    if jump_mode:

        jump.textContent = "飛び：○"
        jump.style.color = "#7fff00"

    else:

        jump.textContent = "飛び：×"
        jump.style.color = "#ff8888"


# =========================
# 難易度変更
# =========================
@when("change", "#level_select")
def change_level(event):

    global MOVE_LEVEL

    MOVE_LEVEL = int(event.target.value)
    update_level_display()

    # 初期配置に戻す
    restart_game(event)

    level_names = [
        "やさしい",
        "ふつう",
        "むずかしい",
        "とてもむずかしい"
    ]

    document.getElementById(
        "game_message"
    ).textContent = (
        f"難易度：{level_names[MOVE_LEVEL]}"
    )

# =========================
# ゲームモード変更
# =========================
@when("change", "#game_mode_select")
def change_game_mode(event):

    global GAME_MODE

    GAME_MODE = event.target.value

    # 初期配置に戻す
    restart_game(event)

    if GAME_MODE == "solo":

        message = "一人用パズルモード"

    else:

        message = "二人対戦モード"

    document.getElementById(
        "game_message"
    ).textContent = message

# =========================
# 移動方式変更
# =========================
def change_move_mode(mode):

    global MOVE_MODE

    if MOVE_MODE == mode:
        return

    MOVE_MODE = mode

    # 初期配置に戻す
    restart_game(None)

    update_move_buttons()

    label = (
        "1コマずつ"
        if MOVE_MODE == "one"
        else "ちょくせん"
    )

    document.getElementById(
        "game_message"
    ).textContent = f"{label}に変更しました"


# =========================
# 1コマずつボタン
# =========================
@when("click", "#move_one_button")
def select_move_one(event):

    change_move_mode("one")


# =========================
# ちょくせんボタン
# =========================
@when("click", "#move_straight_button")
def select_move_straight(event):

    change_move_mode("straight")

# =========================
# 完成図の描画
# =========================
def draw_answer_board():

    if not answer_board:
        return

 # 確認用
    document.getElementById(
        "answer_area"
    ).querySelector("p").textContent = "完成図"



    answer_canvas.width = COLS * CELL
    answer_canvas.height = ROWS * CELL

    answer_ctx.fillStyle = "#505050"

    answer_ctx.fillRect(
        0, 0,
        answer_canvas.width,
        answer_canvas.height
    )

    # =========================
    # タイル画像の描画
    # =========================
    for y in range(ROWS):

        for x in range(COLS):

            tile = board[y][x]

            if tile and tile.get("image_name"):

                folder = tile.get("folder", "")
                name = tile["image_name"]

                path = f"images/{folder}/{name}"

                img = image_cache.get(path)

                if img is not None:

                    # 駒サイズをセルの80％にする
                    size = int(CELL * 0.8)

                    # セルの中央に配置する
                    offset = (CELL - size) / 2

                    answer_ctx.drawImage(
                        img,
                        x * CELL + offset,
                        y * CELL + offset,
                        size,
                        size
                    )

    # =========================
    # ピース画像の描画
    # =========================
    size = int(CELL * 0.8)
    offset = (CELL - size) / 2

    for y in range(ROWS):

        for x in range(COLS):

            p = answer_board[y][x]

            if p:

                folder = p["folder"]
                name = p["image_name"]

                path = f"player/{folder}/{name}"

                img = image_cache.get(path)

                if img is not None:

                    answer_ctx.drawImage(
                        img,
                        x * CELL + offset,
                        y * CELL + offset,
                        size,
                        size
                    )


    # =========================
    # 完成図の格子線の描画
    # =========================
    if grid_visible:

        answer_ctx.strokeStyle = grid_color
        answer_ctx.lineWidth = grid_width

        answer_ctx.beginPath()

        # 縦の格子線
        for x in range(COLS + 1):

            px = x * CELL

            answer_ctx.moveTo(px, 0)
            answer_ctx.lineTo(px, ROWS * CELL)

        # 横の格子線
        for y in range(ROWS + 1):

            py = y * CELL

            answer_ctx.moveTo(0, py)
            answer_ctx.lineTo(COLS * CELL, py)

        answer_ctx.stroke()

    # # ヒントで選択した完成図のピース
    # if hint_level == 2 and hint_cell is not None:

    #     gx, gy = hint_cell

    #     answer_ctx.strokeStyle = "#00ff00"
    #     answer_ctx.lineWidth = 8

    #     answer_ctx.strokeRect(
    #         gx * CELL + 4,
    #         gy * CELL + 4,
    #         CELL - 8,
    #         CELL - 8
    #     )


# =========================
# 移動方式のボタン表示更新
# =========================
def update_move_buttons():

    one_button = document.getElementById(
        "move_one_button"
    )

    straight_button = document.getElementById(
        "move_straight_button"
    )

    one_button.classList.toggle(
        "move_selected",
        MOVE_MODE == "one"
    )

    straight_button.classList.toggle(
        "move_selected",
        MOVE_MODE == "straight"
    )



# =========================
# ヒントピースの強調表示
# =========================
def draw_hint_piece():

    if hint_level != 2:
        return

    if hint_piece is None:
        return

    x = hint_piece["x"] * CELL
    y = hint_piece["y"] * CELL

    ctx.strokeStyle = "#00ff00"
    ctx.lineWidth = CELL * 0.1

    ctx.strokeRect(
        x + CELL * 0.08,
        y + CELL * 0.08,
        CELL * 0.84,
        CELL * 0.84
    )

# =========================
# 移動方式のボタン表示更新
# =========================
def update_move_buttons():

    one_button = document.getElementById(
        "move_one_button"
    )

    straight_button = document.getElementById(
        "move_straight_button"
    )

    one_button.classList.toggle(
        "move_selected",
        MOVE_MODE == "one"
    )

    straight_button.classList.toggle(
        "move_selected",
        MOVE_MODE == "straight"
    )


# =========================
# 移動方式変更
# =========================
def change_move_mode(mode):

    global MOVE_MODE

    # 同じ移動方式なら変更しない
    if MOVE_MODE == mode:
        return

    MOVE_MODE = mode

    # 初期配置に戻す
    restart_game(None)

    update_move_buttons()

    label = (
        "1コマずつ"
        if MOVE_MODE == "one"
        else "ちょくせん"
    )

    document.getElementById(
        "game_message"
    ).textContent = f"{label}に変更しました"


# =========================
# 1コマずつボタン
# =========================
@when("click", "#move_one_button")
def select_move_one(event):

    change_move_mode("one")


# =========================
# ちょくせんボタン
# =========================
@when("click", "#move_straight_button")
def select_move_straight(event):

    change_move_mode("straight")



# =========================
# 完成図クリック・タップ処理
# =========================
@when("click", "#answer_canvas")
def select_hint(event):

    global hint_piece
    global hint_cell

    message = document.getElementById(
        "game_message"
    )

    # ヒントレベル確認
    if hint_level != 2:

        message.textContent = (
            f"現在のヒントレベル：{hint_level}"
        )

        return

    if not answer_board:
        return

    # 完成図の座標取得
    rect = answer_canvas.getBoundingClientRect()

    if rect.width <= 0 or rect.height <= 0:
        return

    mx = event.offsetX * answer_canvas.width / rect.width
    my = event.offsetY * answer_canvas.height / rect.height

    gx = int(mx // CELL)
    gy = int(my // CELL)

    if not (0 <= gx < COLS and 0 <= gy < ROWS):
        message.textContent = "完成図の範囲外です"
        return

    hint_piece = None
    hint_cell = (gx, gy)

    # 完成図のピースデータ
    answer = answer_board[gy][gx]

    if answer:

        # 碁盤上の対応するピースを探す
        for p in pieces:

            if (
                p["folder"] == answer["folder"]
                and
                p["image_name"] == answer["image_name"]
            ):

                hint_piece = p

                break

    # 検索結果を表示
    if hint_piece is not None:

        message.textContent = (
            f"ヒント：左から{hint_piece['x'] + 1}列、"
            f"上から{hint_piece['y'] + 1}行"
        )

    else:

        message.textContent = "対応するピースが見つかりません"

    # 再描画
    draw_answer_board()
    draw_game()


# =========================
# ガイドを開く
# =========================
@when("click", "#guide_button")
def show_guide(event):

    document.getElementById(
        "guide_popup"
    ).showModal()


# =========================
# ガイドを閉じる
# =========================
@when("click", "#guide_close")
def close_guide(event):

    document.getElementById(
        "guide_popup"
    ).close()



# =========================
# ゲーム開始
# =========================
canvas.width = WIDTH
canvas.height = HEIGHT

draw_game()

await load_map_list()

# =========================
# 点滅タイマー開始
# =========================
turn_blink_proxy = create_proxy(blink_turn_frame)

turn_blink_timer = setInterval(
    turn_blink_proxy,
    750
)