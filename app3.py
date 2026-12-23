import sqlite3
from datetime import datetime
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="စက်ရုံနှင့် နယ်ရွာ ပစ္စည်းစီမံခန့်ခွဲမှုစနစ်",
    layout="wide",
)

DB_PATH = "factory_inventory.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()

    # ၁။ စက်ရုံမှ ထုတ်ယူထားပြီး ရွာသို့ မပို့ရသေးသော လက်ကျန်
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS factory_raw_stock (
            item_name TEXT PRIMARY KEY,
            quantity INTEGER DEFAULT 0
        )
        """
    )

    # ၂။ ရွာအလိုက် ရောက်ရှိနေသော လက်ကျန်
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS village_stock (
            village_name TEXT,
            item_name TEXT,
            quantity INTEGER DEFAULT 0,
            PRIMARY KEY (village_name, item_name)
        )
        """
    )

    # ၃။ ရွာမှ ပြုပြင်ပြီး စက်ရုံသို့ သီးသန့်ပြန်ဝင်လာသော စာရင်း
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS factory_finished_stock (
            item_name TEXT PRIMARY KEY,
            quantity INTEGER DEFAULT 0
        )
        """
    )

    # ၄။ လုပ်ဆောင်ချက် မှတ်တမ်းများ
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tx_type TEXT,
            item_name TEXT,
            village_name TEXT,
            quantity INTEGER,
            timestamp TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def issue_factory(item_name: str, qty: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO factory_raw_stock (item_name, quantity)
        VALUES (?, ?)
        ON CONFLICT(item_name) DO UPDATE SET quantity = quantity + excluded.quantity
        """,
        (item_name, qty),
    )
    c.execute(
        """
        INSERT INTO transactions (tx_type, item_name, village_name, quantity, timestamp)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            "စက်ရုံမှ ထုတ်ယူခြင်း",
            item_name,
            "စက်ရုံ (အထွက်)",
            qty,
            datetime.now().strftime("%Y-%m-%d %H:%M"),
        ),
    )
    conn.commit()
    conn.close()


def distribute_village(item_name: str, distributions: list[tuple[str, int]]):
    total_needed = sum(q for _, q in distributions)
    conn = get_conn()
    c = conn.cursor()

    row = c.execute(
        "SELECT quantity FROM factory_raw_stock WHERE item_name = ?", (item_name,)
    ).fetchone()
    current_raw = row["quantity"] if row else 0

    if total_needed > current_raw:
        conn.close()
        return False, f"စက်ရုံလက်ကျန် ({current_raw}) မလုံလောက်ပါ။ လိုအပ်ချက်: {total_needed}"

    c.execute(
        "UPDATE factory_raw_stock SET quantity = quantity - ? WHERE item_name = ?",
        (total_needed, item_name),
    )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    for village, qty in distributions:
        c.execute(
            """
            INSERT INTO village_stock (village_name, item_name, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(village_name, item_name)
            DO UPDATE SET quantity = quantity + excluded.quantity
            """,
            (village, item_name, qty),
        )
        c.execute(
            """
            INSERT INTO transactions (tx_type, item_name, village_name, quantity, timestamp)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("ရွာသို့ ပေးပို့ခြင်း", item_name, village, qty, now_str),
        )

    conn.commit()
    conn.close()
    return True, f"{item_name} စုစုပေါင်း {total_needed} ခုကို ရွာများသို့ ခွဲဝေပြီးပါပြီ။"


def return_factory(village: str, item_name: str, qty: int):
    conn = get_conn()
    c = conn.cursor()

    row = c.execute(
        "SELECT quantity FROM village_stock WHERE village_name = ? AND item_name = ?",
        (village, item_name),
    ).fetchone()
    current_v_qty = row["quantity"] if row else 0

    if qty > current_v_qty:
        conn.close()
        return False, f'"{village}" ရွာတွင် {item_name} လက်ကျန် ({current_v_qty}) သာ ရှိပါသည်။'

    c.execute(
        "UPDATE village_stock SET quantity = quantity - ? WHERE village_name = ? AND item_name = ?",
        (qty, village, item_name),
    )

    # ပထမ စက်ရုံကုန်ကြမ်းစာရင်းထဲ မထည့်ဘဲ ပြုပြင်ပြီး ကုန်ချော သီးသန့်စာရင်းထဲ ထည့်ခြင်း
    c.execute(
        """
        INSERT INTO factory_finished_stock (item_name, quantity)
        VALUES (?, ?)
        ON CONFLICT(item_name)
        DO UPDATE SET quantity = quantity + excluded.quantity
        """,
        (item_name, qty),
    )

    c.execute(
        """
        INSERT INTO transactions (tx_type, item_name, village_name, quantity, timestamp)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            "ပြုပြင်ပြီး စက်ရုံပြန်ဝင်",
            item_name,
            village,
            qty,
            datetime.now().strftime("%Y-%m-%d %H:%M"),
        ),
    )

    conn.commit()
    conn.close()
    return True, f'"{village}" ရွာမှ ပြုပြင်ပြီး {item_name} = {qty} ခု သီးသန့်စာရင်းသွင်းပြီးပါပြီ။'


def load_df(query: str, params: tuple = ()):
    conn = get_conn()
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df


init_db()

st.title("စက်ရုံနှင့် နယ်ရွာ ပစ္စည်းစီမံခန့်ခွဲမှုစနစ်")

# ၁။ လက်ကျန်စာရင်း ၃ မျိုး
col1, col2, col3 = st.columns(3)

with col1:
    st.subheader("၁။ စက်ရုံမှ ထုတ်ယူထားသော လက်ကျန်")
    raw_df = load_df("SELECT item_name AS ပစ္စည်း, quantity AS လက်ကျန် FROM factory_raw_stock")
    st.dataframe(raw_df, use_container_width=True, hide_index=True)

with col2:
    st.subheader("၂။ ရွာအလိုက် လက်ကျန် (ပြုပြင်ဆဲ)")
    village_df = load_df(
        """
        SELECT village_name AS ရွာ, item_name AS ပစ္စည်း, quantity AS လက်ကျန်
        FROM village_stock
        WHERE quantity > 0
        ORDER BY village_name, item_name
        """
    )
    st.dataframe(village_df, use_container_width=True, hide_index=True)

with col3:
    st.subheader("၃။ ပြုပြင်ပြီး စက်ရုံပြန်ဝင် (သီးသန့်)")
    finished_df = load_df(
        "SELECT item_name AS ပစ္စည်း, quantity AS ပြန်ဝင်လက်ကျန် FROM factory_finished_stock"
    )
    st.dataframe(finished_df, use_container_width=True, hide_index=True)

st.divider()

# ၂။ စာရင်းသွင်းရန် Form ၃ ခု
f1, f2, f3 = st.columns(3)

with f1:
    st.markdown("### ၁။ စက်ရုံမှ ပစ္စည်းထုတ်ယူရန်")
    with st.form("issue_form", clear_on_submit=True):
        item_issue = st.text_input("ပစ္စည်းအမည်", placeholder="a")
        qty_issue = st.number_input("ထုတ်ယူမည့် အရေအတွက်", min_value=1, step=1, value=100)
        if st.form_submit_button("စက်ရုံမှ ထုတ်ယူမည်", use_container_width=True):
            if item_issue.strip():
                issue_factory(item_issue.strip(), int(qty_issue))
                st.success(f"{item_issue.strip()} = {int(qty_issue)} ထုတ်ယူပြီးပါပြီ။")
                st.rerun()
            else:
                st.error("ပစ္စည်းအမည် ထည့်ပါ။")

with f2:
    st.markdown("### ၂။ နယ်ရွာများသို့ ခွဲဝေပေးရန်")
    with st.form("dist_form", clear_on_submit=True):
        item_dist = st.text_input("ပစ္စည်းအမည်", key="dist_item", placeholder="a")
        dist_text = st.text_area(
            "ရွာနှင့် အရေအတွက် (တစ်ကြောင်းတစ်ခု)",
            placeholder="က=10\nခ=15\nဂ=5\nင=20\nဆ=25\nည=12\nထ=13",
            height=150,
        )
        if st.form_submit_button("ရွာများသို့ ပေးပို့မည်", use_container_width=True):
            pairs = []
            parse_ok = True
            for line in dist_text.splitlines():
                line = line.strip()
                if not line:
                    continue
                sep = "=" if "=" in line else (":" if ":" in line else None)
                if not sep:
                    parse_ok = False
                    break
                v_name, q_str = [x.strip() for x in line.split(sep, 1)]
                if not v_name or not q_str.isdigit() or int(q_str) <= 0:
                    parse_ok = False
                    break
                pairs.append((v_name, int(q_str)))

            if not item_dist.strip() or not parse_ok or not pairs:
                st.error("ပစ္စည်းအမည်နှင့် `က=10` ပုံစံ မှန်ကန်စွာ ထည့်ပါ။")
            else:
                ok, msg = distribute_village(item_dist.strip(), pairs)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

with f3:
    st.markdown("### ၃။ ပြုပြင်ပြီး စက်ရုံသို့ ပြန်သွင်းရန်")
    with st.form("return_form", clear_on_submit=True):
        v_ret = st.text_input("ပြန်ပို့သည့် ရွာအမည်", placeholder="က")
        item_ret = st.text_input("ပစ္စည်းအမည်", key="ret_item", placeholder="a")
        qty_ret = st.number_input("ပြန်ဝင်မည့် အရေအတွက်", min_value=1, step=1, value=5)
        if st.form_submit_button("စက်ရုံသို့ ပြန်သွင်းမည်", use_container_width=True):
            if v_ret.strip() and item_ret.strip():
                ok, msg = return_factory(v_ret.strip(), item_ret.strip(), int(qty_ret))
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
            else:
                st.error("ရွာအမည်နှင့် ပစ္စည်းအမည် ထည့်ပါ။")

st.divider()

# ၃။ လုပ်ဆောင်ချက် မှတ်တမ်းနှင့် CSV Download
st.subheader("နောက်ဆုံး လုပ်ဆောင်ခဲ့သော မှတ်တမ်းများ")
tx_df = load_df(
    """
    SELECT timestamp AS အချိန်,
           tx_type AS အမျိုးအစား,
           village_name AS ရွာ_နေရာ,
           item_name AS ပစ္စည်း,
           quantity AS အရေအတွက်
    FROM transactions
    ORDER BY id DESC
    LIMIT 100
    """
)
st.dataframe(tx_df, use_container_width=True, hide_index=True)

if not tx_df.empty:
    csv_data = tx_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label="မှတ်တမ်း CSV ဖိုင် ဒေါင်းလုဒ်လုပ်ရန်",
        data=csv_data,
        file_name="factory_transactions.csv",
        mime="text/csv",
    )