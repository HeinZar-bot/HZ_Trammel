from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'factory_secret_key'
DB_NAME = 'factory_inventory.db'

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    
    # ၁။ စက်ရုံမှ ထုတ်ယူထားပြီး ရွာသို့ မပို့ရသေးသော လက်ကျန် (Unallocated Factory Stock)
    c.execute('''CREATE TABLE IF NOT EXISTS factory_raw_stock (
                    item_name TEXT PRIMARY KEY,
                    quantity INTEGER DEFAULT 0
                )''')
                
    # ၂။ ရွာအလိုက် ရောက်ရှိနေသော လက်ကျန် (Village Stock)
    c.execute('''CREATE TABLE IF NOT EXISTS village_stock (
                    village_name TEXT,
                    item_name TEXT,
                    quantity INTEGER DEFAULT 0,
                    PRIMARY KEY (village_name, item_name)
                )''')
                
    # ၃။ ရွာမှ ပြုပြင်ပြီး စက်ရုံသို့ သီးသန့်ပြန်ဝင်လာသော စာရင်း (Finished Goods Stock)
    c.execute('''CREATE TABLE IF NOT EXISTS factory_finished_stock (
                    item_name TEXT PRIMARY KEY,
                    quantity INTEGER DEFAULT 0
                )''')
                
    # ၄။ လုပ်ဆောင်ချက် မှတ်တမ်းများ (Transaction History)
    c.execute('''CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tx_type TEXT,
                    item_name TEXT,
                    village_name TEXT,
                    quantity INTEGER,
                    timestamp TEXT
                )''')
    conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def index():
    conn = get_db_connection()
    raw_stocks = conn.execute('SELECT * FROM factory_raw_stock').fetchall()
    village_stocks = conn.execute('SELECT * FROM village_stock WHERE quantity > 0 ORDER BY village_name').fetchall()
    finished_stocks = conn.execute('SELECT * FROM factory_finished_stock').fetchall()
    transactions = conn.execute('SELECT * FROM transactions ORDER BY id DESC LIMIT 20').fetchall()
    conn.close()
    
    return render_template('index.html', 
                           raw_stocks=raw_stocks, 
                           village_stocks=village_stocks, 
                           finished_stocks=finished_stocks,
                           transactions=transactions)

# ၁။ စက်ရုံမှ ပစ္စည်းထုတ်ယူခြင်း
@app.route('/issue_factory', methods=['POST'])
def issue_factory():
    item = request.form['item_name'].strip()
    qty = int(request.form['quantity'])
    
    if qty <= 0:
        flash('အရေအတွက် မှန်ကန်စွာ ထည့်သွင်းပါ။', 'danger')
        return redirect(url_for('index'))
        
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('INSERT INTO factory_raw_stock (item_name, quantity) VALUES (?, ?) ON CONFLICT(item_name) DO UPDATE SET quantity = quantity + ?', (item, qty, qty))
    c.execute('INSERT INTO transactions (tx_type, item_name, village_name, quantity, timestamp) VALUES (?, ?, ?, ?, ?)',
              ('စက်ရုံမှ ထုတ်ယူခြင်း', item, 'စက်ရုံ (အထွက်)', qty, datetime.now().strftime('%Y-%m-%d %H:%M')))
    conn.commit()
    conn.close()
    flash(f'စက်ရုံမှ {item} = {qty} ခု ထုတ်ယူပြီးပါပြီ။', 'success')
    return redirect(url_for('index'))

# ၂။ နယ်ရွာများသို့ ပေးပို့ခြင်း (တစ်ပြိုင်နက် ရွာအများအပြား ပို့နိုင်ရန်)
@app.route('/distribute_village', methods=['POST'])
def distribute_village():
    item = request.form['item_name'].strip()
    villages = request.form.getlist('village_name[]')
    quantities = request.form.getlist('quantity[]')
    
    distributions = []
    total_needed = 0
    for v, q in zip(villages, quantities):
        if v.strip() and q.strip() and int(q) > 0:
            distributions.append((v.strip(), int(q)))
            total_needed += int(q)
            
    if not distributions:
        flash('ရွာအမည်နှင့် အရေအတွက် ထည့်သွင်းပါ။', 'danger')
        return redirect(url_for('index'))
        
    conn = get_db_connection()
    c = conn.cursor()
    
    # စက်ရုံထုတ်ယူထားသော လက်ကျန် လုံလောက်မှု ရှိ/မရှိ စစ်ဆေးခြင်း
    row = c.execute('SELECT quantity FROM factory_raw_stock WHERE item_name = ?', (item,)).fetchone()
    current_raw = row['quantity'] if row else 0
    
    if total_needed > current_raw:
        conn.close()
        flash(f'စက်ရုံမှ ထုတ်ယူထားသော {item} လက်ကျန် ({current_raw}) မလုံလောက်ပါ။ (လိုအပ်ချက်: {total_needed})', 'danger')
        return redirect(url_for('index'))
        
    # စက်ရုံလက်ကျန်မှ နုတ်ယူပြီး ရွာအသီးသီးသို့ ပေါင်းထည့်ခြင်း
    c.execute('UPDATE factory_raw_stock SET quantity = quantity - ? WHERE item_name = ?', (total_needed, item))
    
    for v, q in distributions:
        c.execute('''INSERT INTO village_stock (village_name, item_name, quantity) 
                     VALUES (?, ?, ?) 
                     ON CONFLICT(village_name, item_name) 
                     DO UPDATE SET quantity = quantity + ?''', (v, item, q, q))
        c.execute('INSERT INTO transactions (tx_type, item_name, village_name, quantity, timestamp) VALUES (?, ?, ?, ?, ?)',
                  ('ရွာသို့ ပေးပို့ခြင်း', item, v, q, datetime.now().strftime('%Y-%m-%d %H:%M')))
                  
    conn.commit()
    conn.close()
    flash(f'{item} စုစုပေါင်း {total_needed} ခုကို ရွာများသို့ ခွဲဝေပေးပြီးပါပြီ။', 'success')
    return redirect(url_for('index'))

# ၃။ ပြုပြင်ပြီး ပစ္စည်းများ ရွာမှ စက်ရုံသို့ ပြန်ဝင်ခြင်း (သီးသန့်စာရင်း)
@app.route('/return_factory', methods=['POST'])
def return_factory():
    village = request.form['village_name'].strip()
    item = request.form['item_name'].strip()
    qty = int(request.form['quantity'])
    
    if qty <= 0:
        flash('အရေအတွက် မှန်ကန်စွာ ထည့်သွင်းပါ။', 'danger')
        return redirect(url_for('index'))
        
    conn = get_db_connection()
    c = conn.cursor()
    
    # ရွာတွင် ပစ္စည်းလက်ကျန် ရှိ/မရှိ စစ်ဆေးခြင်း
    row = c.execute('SELECT quantity FROM village_stock WHERE village_name = ? AND item_name = ?', (village, item)).fetchone()
    current_v_qty = row['quantity'] if row else 0
    
    if qty > current_v_qty:
        conn.close()
        flash(f'"{village}" ရွာတွင် {item} လက်ကျန် ({current_v_qty}) သာ ရှိပါသည်။', 'danger')
        return redirect(url_for('index'))
        
    # ရွာလက်ကျန်မှ နုတ်ယူခြင်း
    c.execute('UPDATE village_stock SET quantity = quantity - ? WHERE village_name = ? AND item_name = ?', (qty, village, item))
    
    # စက်ရုံ ပြုပြင်ပြီး သီးသန့်စာရင်း (factory_finished_stock) ထဲသို့ ထည့်သွင်းခြင်း
    c.execute('''INSERT INTO factory_finished_stock (item_name, quantity) 
                 VALUES (?, ?) 
                 ON CONFLICT(item_name) 
                 DO UPDATE SET quantity = quantity + ?''', (item, qty, qty))
                 
    c.execute('INSERT INTO transactions (tx_type, item_name, village_name, quantity, timestamp) VALUES (?, ?, ?, ?, ?)',
              ('ပြုပြင်ပြီး စက်ရုံပြန်ဝင်', item, village, qty, datetime.now().strftime('%Y-%m-%d %H:%M')))
              
    conn.commit()
    conn.close()
    flash(f'"{village}" ရွာမှ ပြုပြင်ပြီး {item} = {qty} ခု စက်ရုံသို့ သီးသန့်စာရင်းသွင်းပြီးပါပြီ။', 'success')
    return redirect(url_for('index'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)