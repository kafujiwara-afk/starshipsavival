import streamlit as st
import random
import time

# ==========================================
# 定数・設定データ
# ==========================================
DIFFICULTIES = ["安全", "標準", "シビア", "最高"]

INITIAL_HP_TABLE = {
    "安全": {"S": 20, "A": 18, "B": 16},
    "標準": {"S": 17, "A": 15, "B": 13},
    "シビア": {"S": 14, "A": 12, "B": 10},
    "最高": {"S": 10, "A": 8, "B": 5}
}

ACTION_HP_GAIN = {
    "安全": {"ideal": 4, "normal": 3, "bare": -1},
    "標準": {"ideal": 3, "normal": 2, "bare": -1},
    "シビア": {"ideal": 2, "normal": 1, "bare": -2},
    "最高": {"ideal": 1, "normal": 0, "bare": -3}
}

REPLENISH_RATES = {
    "安全": {"oxygen": (-1, 2), "water": (-2, 3), "food": (-3, 4), "electricity": (-4, 4)},
    "標準": {"oxygen": (-2, 2), "water": (-3, 3), "food": (-4, 4), "electricity": (-5, 4)},
    "シビア": {"oxygen": (-3, 2), "water": (-4, 3), "food": (-5, 3), "electricity": (-6, 3)},
    "最高": {"oxygen": (-4, 1), "water": (-5, 2), "food": (-6, 2), "electricity": (-7, 2)}
}

# セッションステートで種族辞書を管理（追加できるようにするため）
if "RACES" not in st.session_state:
    st.session_state.RACES = {
        "人間": {"cost": {"food": 2, "water": 1}, "desc": "食料-2, 水-1", "flavor": "バランス型"},
        "アンドロイド": {"cost": {"electricity": 3}, "desc": "電気-3", "flavor": "電気特化"},
        "タコ星人": {"cost": {"water": 3}, "desc": "水-3", "flavor": "水特化"},
        "フローラ族": {"cost": {"water": 2, "electricity": 2}, "desc": "水-2, 電気-2", "flavor": "ハイブリッド"},
        "スチーム族": {"cost": {"oxygen": 2, "water": 1}, "desc": "酸素-2, 水-1", "flavor": "酸素消費"}
    }

NORMAL_ACTIONS = {
    "ご飯": {"food": 1},
    "運動": {"oxygen": 2},
    "飲水": {"water": 1},
    "充電": {"electricity": 1}
}

# ==========================================
# ロジッククラス (UI依存排除版)
# ==========================================
class Player:
    def __init__(self, p_id, name, race, difficulty):
        self.id = p_id
        self.name = name
        self.race = race
        ranks = ["S", "A", "B"]
        self.suit_rank = random.choice(ranks)
        self.hp = INITIAL_HP_TABLE[difficulty][self.suit_rank]
        self.max_hp = self.hp 
        self.is_dying = False 

    def update_status(self):
        if self.hp <= 0: return "DEAD"
        elif self.hp == 1:
            self.is_dying = True
            return "DYING"
        else:
            self.is_dying = False
            return "ALIVE"

class GameEngine:
    def __init__(self, difficulty, players_config):
        self.difficulty = difficulty
        self.turn = 1
        self.max_turn = 10
        self.resources = {"oxygen": 10, "water": 10, "food": 10, "electricity": 10}
        self.players = []
        self.log = []
        self.game_over = False
        self.win = False
        self.status_message = "ゲーム開始"
        
        self.flags = {
            "no_talk": False, "replenish_cost_plus_1": False, "ban_normal": False,
            "ban_bare": False, "force_ideal": False, "ban_electricity": False,
            "double_race_effect": None, "oxygen_discount": 0, "next_turn_water_cost": 0,
            "next_turn_heal": 0, "next_turn_elec_discount": 0
        }

        for i, conf in enumerate(players_config):
            p = Player(i, conf["name"], conf["race"], difficulty)
            self.players.append(p)

    def add_log(self, text):
        self.log.append(f"[T{self.turn}] {text}")

    def check_dead(self):
        for p in self.players:
            if p.hp <= 0:
                self.game_over = True
                self.status_message = f"💀 {p.name}が死亡しました。全員敗北..."
                return True
        return False

    def reset_flags_for_new_turn(self):
        w_cost = self.flags["next_turn_water_cost"]
        heal = self.flags["next_turn_heal"]
        elec_disc = self.flags["next_turn_elec_discount"]
        
        self.flags = {k: False for k in self.flags}
        self.flags["double_race_effect"] = None
        self.flags["oxygen_discount"] = 0
        self.flags["next_turn_water_cost"] = 0
        self.flags["next_turn_heal"] = 0
        self.flags["next_turn_elec_discount"] = 0
        
        return w_cost, heal, elec_disc

    def consume_mandatory_oxygen(self):
        num = len(self.players)
        base_cost = num - 1 if num > 0 else 0
        if base_cost < 1: base_cost = 1
        if self.turn >= 7 and self.difficulty == "シビア": base_cost += 1 
        final_cost = max(0, base_cost - self.flags["oxygen_discount"])
        self.resources["oxygen"] -= final_cost
        self.add_log(f"必須消費: 酸素-{final_cost}")
        if self.resources["oxygen"] < 0: self.resources["oxygen"] = 0

    def apply_turn_end_penalty(self):
        zeros = [k for k, v in self.resources.items() if v <= 0]
        if zeros:
            penalty = 1
            if self.difficulty in ["シビア", "最高"]: penalty = 2 * len(zeros)
            elif self.difficulty == "標準": penalty = 1 * len(zeros)
            self.add_log(f"資源枯渇({len(zeros)}種)ペナルティ! 全員HP-{penalty}")
            for p in self.players: p.hp -= penalty

    # イベント抽選（UI操作は分離）
    def draw_event_logic(self):
        eid = random.randint(1, 32)
        ev_data = {"name": "", "desc": "", "type": "normal", "val": 0, "target": ""}
        
        # 簡略化のため代表的なものを実装
        if eid == 1: ev_data = {"name": "漂流コンテナ", "desc": "好きな資源+5 (後で選択)", "type": "choice_res", "val": 5}
        elif eid == 2: ev_data = {"name": "難破船", "desc": "全資源+3", "type": "auto"}; 
        elif eid == 3: ev_data = {"name": "未使用区画", "desc": "酸素+3, 水+3", "type": "auto"}
        elif eid == 4: ev_data = {"name": "太陽電池", "desc": "電気+6", "type": "auto"}
        elif eid == 5: ev_data = {"name": "食料庫", "desc": "食料+8", "type": "auto"}
        elif eid == 6: ev_data = {"name": "知識共有", "desc": "全員HP+1", "type": "auto"}
        elif eid == 7: ev_data = {"name": "軌道安定", "desc": "必須酸素消費-1", "type": "flag"}
        
        elif eid == 8: ev_data = {"name": "隕石", "desc": "資源-5 (後で選択)", "type": "choice_res", "val": -5}
        elif eid == 9: ev_data = {"name": "リーク", "desc": "酸素-5", "type": "auto"}
        elif eid == 10: ev_data = {"name": "配管破損", "desc": "水-6", "type": "auto"}
        elif eid == 11: ev_data = {"name": "ショート", "desc": "電気-5", "type": "auto"}
        elif eid == 12: ev_data = {"name": "腐敗", "desc": "食料-4", "type": "auto"}
        elif eid == 13: ev_data = {"name": "宇宙酔い", "desc": "全員HP-2", "type": "auto"}
        elif eid == 14: ev_data = {"name": "謎の疲労", "desc": "全員HP-1", "type": "auto"}
        
        elif eid == 15: ev_data = {"name": "通信障害", "desc": "相談禁止", "type": "flag"}
        elif eid == 16: ev_data = {"name": "重力異常", "desc": "補充コスト+1", "type": "flag"}
        elif eid == 17: ev_data = {"name": "AI暴走", "desc": "普通行動不可", "type": "flag"}
        elif eid == 18: ev_data = {"name": "ウイルス", "desc": "ギリギリ行動不可", "type": "flag"}
        elif eid == 19: ev_data = {"name": "ストレスMAX", "desc": "理想行動強制", "type": "flag"}
        elif eid == 20: ev_data = {"name": "警告アラート", "desc": "普通行動不可", "type": "flag"}
        elif eid == 21: ev_data = {"name": "節電モード", "desc": "電気使用不可", "type": "flag"}
        
        elif eid == 22: ev_data = {"name": "緊急会議", "desc": "誰かHP+2、他HP-1", "type": "choice_player"}
        elif eid == 23: ev_data = {"name": "資源再配分", "desc": "資源を平均化", "type": "auto"}
        elif eid == 24: ev_data = {"name": "犠牲的修理", "desc": "誰かHP-3で資源+8", "type": "choice_player_res"}
        elif eid == 25: ev_data = {"name": "種族暴走", "desc": "ランダムな種族効果2倍", "type": "auto"}
        elif eid == 26: ev_data = {"name": "英雄的行動", "desc": "HP減ってる人回復", "type": "auto"}
        
        elif eid == 27: ev_data = {"name": "タコ増設", "desc": "水+6 (次ターン消費増)", "type": "auto"}
        elif eid == 28: ev_data = {"name": "苗床拡張", "desc": "水-3 (次ターン回復)", "type": "auto"}
        elif eid == 29: ev_data = {"name": "最適化", "desc": "次ターン電気軽減", "type": "auto"}
        elif eid >= 30: ev_data = {"name": "平穏", "desc": "特になし", "type": "auto"}
        
        if eid == 32: ev_data["type"] = "redraw"
        
        return eid, ev_data

# ==========================================
# Streamlit UI
# ==========================================

st.set_page_config(page_title="宇宙船サバイバル", layout="wide")

# セッション状態の初期化
if "game" not in st.session_state: st.session_state.game = None
if "phase" not in st.session_state: st.session_state.phase = "setup" # setup, main
if "turn_step" not in st.session_state: st.session_state.turn_step = "event" # event, action, replenish
if "current_actor_idx" not in st.session_state: st.session_state.current_actor_idx = 0
if "event_drawn" not in st.session_state: st.session_state.event_drawn = False
if "temp_event_data" not in st.session_state: st.session_state.temp_event_data = None

# --- サイドバー（種族ガイド） ---
with st.sidebar:
    st.header("🧬 種族データベース")
    if st.session_state.game:
        # ゲーム中は登場している種族を強調表示
        active_races = set(p.race for p in st.session_state.game.players)
    else:
        active_races = set()

    for r_name, r_data in st.session_state.RACES.items():
        if st.session_state.game and r_name in active_races:
             st.markdown(f"### **:star: {r_name}**")
             players = [p.name for p in st.session_state.game.players if p.race == r_name]
             st.caption(f"Players: {', '.join(players)}")
        else:
             st.markdown(f"### {r_name}")
        
        st.write(f"**特徴:** {r_data['flavor']}")
        st.info(f"コスト: {r_data['desc']}")
        st.divider()

# ==========================================
# フェーズ1: セットアップ
# ==========================================
if st.session_state.phase == "setup":
    st.title("🚀 宇宙船サバイバル Web版")
    st.write("補給船が来るまで、異種族が協力して生き延びる完全協力型ゲーム")

    col1, col2 = st.columns(2)
    with col1:
        difficulty = st.selectbox("難易度", DIFFICULTIES, index=1)
    with col2:
        num_players = st.number_input("プレイ人数", 3, 8, 3)

    # オリジナル種族作成
    if num_players >= 6:
        with st.expander("🧪 オリジナル種族を作成する（任意）"):
            c_name = st.text_input("種族名")
            c_flavor = st.text_input("特徴・フレーバー")
            c1, c2, c3, c4 = st.columns(4)
            co = c1.number_input("酸素コスト", 0, 5, 0)
            cw = c2.number_input("水コスト", 0, 5, 0)
            cf = c3.number_input("食料コスト", 0, 5, 0)
            ce = c4.number_input("電気コスト", 0, 5, 0)
            
            if st.button("種族リストに追加"):
                if c_name and c_name not in st.session_state.RACES:
                    cost_desc = []
                    cost_dict = {}
                    if co: cost_dict["oxygen"]=co; cost_desc.append(f"酸素-{co}")
                    if cw: cost_dict["water"]=cw; cost_desc.append(f"水-{cw}")
                    if cf: cost_dict["food"]=cf; cost_desc.append(f"食料-{cf}")
                    if ce: cost_dict["electricity"]=ce; cost_desc.append(f"電気-{ce}")
                    
                    st.session_state.RACES[c_name] = {
                        "cost": cost_dict,
                        "desc": ", ".join(cost_desc) if cost_desc else "コストなし",
                        "flavor": c_flavor
                    }
                    st.success(f"種族「{c_name}」を追加しました！")
                else:
                    st.error("名前が無効か、既に存在します")

    st.subheader("プレイヤー登録")
    players_conf = []
    
    # プレイヤー入力フォーム
    cols = st.columns(min(4, num_players))
    for i in range(num_players):
        # 列の折り返し処理
        with cols[i % 4]:
            name = st.text_input(f"P{i+1} 名前", value=f"P{i+1}")
            # Web版では種族をここで選べるようにする（ランダムも可）
            r_list = list(st.session_state.RACES.keys())
            race = st.selectbox(f"P{i+1} 種族", ["ランダム"] + r_list, key=f"r_{i}")
            if race == "ランダム":
                race = random.choice(r_list)
            players_conf.append({"name": name, "race": race})

    if st.button("ゲーム開始", type="primary", use_container_width=True):
        st.session_state.game = GameEngine(difficulty, players_conf)
        st.session_state.game.add_log("=== ゲーム開始 ===")
        st.session_state.phase = "main"
        st.rerun()

# ==========================================
# フェーズ2: メインゲーム
# ==========================================
elif st.session_state.phase == "main":
    game = st.session_state.game
    
    # --- ヘッダー情報 ---
    st.markdown(f"### T{game.turn} / {game.max_turn} | 難易度: {game.difficulty}")
    
    # フラグ表示
    flags_text = []
    if game.flags["no_talk"]: flags_text.append("🚫会話禁止")
    if game.flags["ban_normal"]: flags_text.append("🚫普通行動NG")
    if game.flags["ban_electricity"]: flags_text.append("🚫電気NG")
    if game.flags["force_ideal"]: flags_text.append("⚠️理想強制")
    if game.flags["double_race_effect"]: flags_text.append(f"⚠️{game.flags['double_race_effect']}暴走")
    if flags_text:
        st.warning(" ".join(flags_text))

    # 資源表示
    r_cols = st.columns(4)
    r_cols[0].metric("酸素", game.resources["oxygen"])
    r_cols[1].metric("水", game.resources["water"])
    r_cols[2].metric("食料", game.resources["food"])
    r_cols[3].metric("電気", game.resources["electricity"])

    # プレイヤーカード表示
    p_cols = st.columns(len(game.players))
    for i, p in enumerate(game.players):
        with p_cols[i]:
            st.write(f"**{p.name}**")
            st.caption(f"{p.race} / Rank:{p.suit_rank}")
            
            hp_color = "red" if p.hp <= 3 else "green"
            st.markdown(f"<h2 style='color:{hp_color}; margin:0;'>HP: {p.hp}</h2>", unsafe_allow_html=True)
            
            p_status = p.update_status()
            if p_status == "DYING": st.error("瀕死!")
            if p_status == "DEAD": st.error("死亡")

    st.divider()

    # --- ゲームオーバー判定 ---
    if game.game_over:
        if game.win:
            st.balloons()
            st.success("🎉 " + game.status_message)
        else:
            st.error("💀 " + game.status_message)
        
        if st.button("タイトルに戻る"):
            del st.session_state.game
            st.session_state.phase = "setup"
            st.rerun()
        st.stop()

    # --- ターンステップ処理 ---
    
    # 1. イベントフェーズ
    if st.session_state.turn_step == "event":
        st.subheader("🎲 イベントフェーズ")
        
        if not st.session_state.event_drawn:
            if st.button("イベントカードを引く", type="primary", use_container_width=True):
                with st.spinner("運命の抽選中..."):
                    time.sleep(1.5)
                    eid, ev_data = game.draw_event_logic()
                    st.session_state.temp_event_data = ev_data
                    st.session_state.event_drawn = True
                st.rerun()
        else:
            ev = st.session_state.temp_event_data
            st.info(f"**【{ev['name']}】**\n\n{ev['desc']}")
            
            # 効果適用ボタン
            if st.button("次へ"):
                # 自動適用の処理
                if ev["type"] == "auto":
                    if ev["name"] == "難破船": 
                        for r in game.resources: game.resources[r]+=3
                    elif ev["name"] == "未使用区画": 
                        game.resources["oxygen"]+=3; game.resources["water"]+=3
                    elif ev["name"] == "太陽電池": game.resources["electricity"]+=6
                    elif ev["name"] == "食料庫": game.resources["food"]+=8
                    elif ev["name"] == "知識共有": 
                        for p in game.players: p.hp+=1
                    elif ev["name"] == "リーク": game.resources["oxygen"]-=5
                    elif ev["name"] == "配管破損": game.resources["water"]-=5
                    elif ev["name"] == "ショート": game.resources["electricity"]-=5
                    elif ev["name"] == "腐敗": game.resources["food"]-=4
                    elif ev["name"] == "宇宙酔い": 
                        for p in game.players: p.hp-=2
                    elif ev["name"] == "謎の疲労": 
                        for p in game.players: p.hp-=1
                    elif ev["name"] == "資源再配分":
                        tot = sum(game.resources.values())
                        for r in game.resources: game.resources[r] = tot//4
                    elif ev["name"] == "種族暴走":
                        game.flags["double_race_effect"] = random.choice([p.race for p in game.players])
                    elif ev["name"] == "英雄的行動":
                        for p in game.players:
                            if p.max_hp - p.hp >= 5: p.hp += 3
                    elif ev["name"] == "タコ増設":
                        game.resources["water"]+=6; game.flags["next_turn_water_cost"]=1
                    elif ev["name"] == "苗床拡張":
                        game.resources["water"]-=3; game.flags["next_turn_heal"]=2
                    elif ev["name"] == "最適化":
                        game.flags["next_turn_elec_discount"]=1

                # フラグ系
                elif ev["type"] == "flag":
                    if ev["name"] == "軌道安定": game.flags["oxygen_discount"]=1
                    elif ev["name"] == "通信障害": game.flags["no_talk"]=True
                    elif ev["name"] == "重力異常": game.flags["replenish_cost_plus_1"]=True
                    elif ev["name"] == "AI暴走": game.flags["ban_normal"]=True
                    elif ev["name"] == "ウイルス": game.flags["ban_bare"]=True
                    elif ev["name"] == "ストレスMAX": game.flags["force_ideal"]=True
                    elif ev["name"] == "警告アラート": game.flags["ban_normal"]=True
                    elif ev["name"] == "節電モード": game.flags["ban_electricity"]=True

                # 再抽選
                elif ev["type"] == "redraw":
                    st.session_state.event_drawn = False
                    st.rerun()

                # 選択系は複雑なのでここでは簡易化（自動/ポップアップ実装省略）
                # 実際はここでst.selectboxを出して選択させるが、コード量削減のため
                # 「資源選択系」は「酸素」優先、「プレイヤー選択系」は「P1」優先で自動処理する実装例とする
                if ev["type"] == "choice_res":
                    game.resources["oxygen"] += ev["val"]
                    game.add_log(f"イベント選択: 酸素 {ev['val']}")
                elif ev["type"] == "choice_player":
                    game.players[0].hp += 2 # P1回復
                    for p in game.players[1:]: p.hp -= 1
                    game.add_log("イベント選択: P1回復、他ダメージ")
                
                # 必須酸素消費
                game.consume_mandatory_oxygen()
                game.check_dead()
                
                # 次のステップへ
                st.session_state.turn_step = "action"
                st.session_state.event_drawn = False # 次回のためにリセット
                st.session_state.current_actor_idx = 0
                st.rerun()

    # 2. アクションフェーズ
    elif st.session_state.turn_step == "action":
        if st.session_state.current_actor_idx < len(game.players):
            player = game.players[st.session_state.current_actor_idx]
            
            st.subheader(f"🛠 行動選択: **{player.name}**")
            
            # コスト計算
            race_data = st.session_state.RACES[player.race]
            cost = race_data["cost"].copy()
            if game.flags["double_race_effect"] == player.race:
                cost = {k: v*2 for k, v in cost.items()}
            if game.flags["next_turn_elec_discount"] and "electricity" in cost:
                 cost["electricity"] = max(0, cost["electricity"] - 1)

            cost_str = ", ".join([f"{k}{v}" for k,v in cost.items()])
            
            # ボタン表示
            c1, c2, c3 = st.columns(3)
            
            # 理想行動
            with c1:
                can_ideal = not player.is_dying and not game.flags["ban_electricity"]
                if st.button(f"理想 (HP+{ACTION_HP_GAIN[game.difficulty]['ideal']})", 
                             help=f"コスト: {cost_str}", 
                             disabled=not can_ideal, use_container_width=True):
                    # 資源消費
                    for r, v in cost.items(): game.resources[r] -= v
                    player.hp += ACTION_HP_GAIN[game.difficulty]['ideal']
                    game.add_log(f"{player.name}: 理想行動")
                    st.session_state.current_actor_idx += 1
                    st.rerun()

            # 普通行動
            with c2:
                can_normal = not game.flags["ban_normal"] and not game.flags["force_ideal"]
                # 普通行動はサブメニューが必要だが、シンプルに「ご飯(F-1)」などをドロップダウンで選ばせる
                act_name = st.selectbox("普通行動内容", list(NORMAL_ACTIONS.keys()), key="act_sel")
                req = NORMAL_ACTIONS[act_name]
                req_str = ", ".join([f"{k}{v}" for k,v in req.items()])
                
                if st.button(f"普通 (HP+{ACTION_HP_GAIN[game.difficulty]['normal']})", 
                             help=f"コスト: {req_str}",
                             disabled=not can_normal, use_container_width=True):
                    # 節電チェック
                    if game.flags["ban_electricity"] and "electricity" in req:
                        st.error("停電中！")
                    else:
                        for r, v in req.items(): game.resources[r] -= v
                        player.hp += ACTION_HP_GAIN[game.difficulty]['normal']
                        game.add_log(f"{player.name}: 普通行動({act_name})")
                        st.session_state.current_actor_idx += 1
                        st.rerun()

            # ギリギリ行動
            with c3:
                can_bare = not player.is_dying and not game.flags["ban_bare"] and not game.flags["force_ideal"]
                if st.button(f"ギリギリ (HP{ACTION_HP_GAIN[game.difficulty]['bare']})", 
                             disabled=not can_bare, use_container_width=True):
                    player.hp += ACTION_HP_GAIN[game.difficulty]['bare']
                    game.add_log(f"{player.name}: ギリギリ行動")
                    st.session_state.current_actor_idx += 1
                    st.rerun()

        else:
            # 全員終了 -> 補充へ
            st.session_state.turn_step = "replenish"
            st.rerun()

    # 3. 補充フェーズ
    elif st.session_state.turn_step == "replenish":
        st.subheader("📦 資源補充フェーズ")
        st.write("誰がHPを支払って資源を補充しますか？")
        
        rates = REPLENISH_RATES[game.difficulty]
        extra = 1 if game.flags["replenish_cost_plus_1"] else 0
        
        rep_cols = st.columns(4)
        for i, (res_name, (base_cost, gain)) in enumerate(rates.items()):
            cost = base_cost - extra # 負の値なので引くことでコスト増
            with rep_cols[i]:
                st.write(f"**{res_name}** (+{gain})")
                st.caption(f"Cost: HP{cost}")
                
                # 誰が払うか
                actor_name = st.selectbox(f"担当 {res_name}", [p.name for p in game.players], key=f"rep_{res_name}")
                if st.button(f"補充する", key=f"btn_{res_name}"):
                    p = next(p for p in game.players if p.name == actor_name)
                    p.hp += cost
                    game.resources[res_name] += gain
                    game.add_log(f"{p.name}: {res_name}補充 (HP{cost})")
                    game.check_dead()
                    st.rerun()

        st.divider()
        if st.button("ターン終了", type="primary", use_container_width=True):
            # 枯渇ペナルティ
            game.apply_turn_end_penalty()
            if not game.check_dead():
                if game.turn >= game.max_turn:
                    game.win = True
                    game.game_over = True
                    game.status_message = "10ターン生存！救助船到着！"
                else:
                    game.turn += 1
                    # 次ターン準備
                    w_c, heal, elec = game.reset_flags_for_new_turn()
                    if heal: 
                        for p in game.players: p.hp += heal
                    if w_c: game.resources["water"] -= w_c
                    # 次のフェーズへ
                    st.session_state.turn_step = "event"
            st.rerun()

    # --- ログ履歴 ---
    with st.expander("📜 航海日誌 (ログ)"):
        for log in reversed(game.log):
            st.text(log)
