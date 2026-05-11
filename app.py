from flask import Flask, render_template, request, redirect, url_for, session, flash
from database import get_connection
from datetime import datetime
import oracledb

app = Flask(__name__)
app.secret_key = 'greencare_key'

# --- HOME PAGE ---
@app.route('/')
def index():
    conn = get_connection()
    if not conn: return "Errore di connessione al Database."
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM Service")
        ts = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM Customer")
        tc = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM Invoice")
        ti = cursor.fetchone()[0]
        cursor.execute("SELECT NVL(SUM(FinalPrice), 0) FROM Invoice")
        tr = cursor.fetchone()[0]
        cursor.close()
        conn.close()
        return render_template('index.html', total_services=ts, total_customers=tc, total_invoices=ti, total_revenue=tr)
    except Exception as e:
        return f"Database Error: {e}"

# --- LOGIN ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        session['user_nome'] = request.form.get('nome')
        session['user_phone'] = request.form.get('telefono')
        session['user_cognome'] = "Rossi"
        return redirect(url_for('dashboard'))
    return render_template('login.html')

# --- DASHBOARD ---
@app.route('/dashboard')
def dashboard():
    if 'user_phone' not in session: return redirect(url_for('login'))
    conn = get_connection()
    user_forms = []
    total_quotes = 0
    total_invoices = 0
    
    if conn:
        cursor = conn.cursor()
        # Richieste recenti
        cursor.execute("""
            SELECT FoID, AddressG, TO_CHAR(DateOF, 'DD/MM/YYYY') 
            FROM FORM 
            WHERE PhoneN = :1 
            ORDER BY DateOF DESC
        """, [session['user_phone']])
        user_forms = cursor.fetchall()
        
        # Conteggio Preventivi
        cursor.execute("""
            SELECT COUNT(*) 
            FROM FORM f 
            JOIN QUOTE q ON f.FoID = q.QuoteID 
            WHERE f.PhoneN = :1
        """, [session['user_phone']])
        total_quotes = cursor.fetchone()[0]

        # Conteggio Lavori Completati (Invoices emesse)
        cursor.execute("""
            SELECT COUNT(*) FROM FORM 
            WHERE PhoneN = :1 AND PWC < SYSDATE
        """, [session['user_phone']])
        total_invoices = cursor.fetchone()[0]

        cursor.close()
        conn.close()
    return render_template('customer_dashboard.html', forms=user_forms, total_quotes=total_quotes, total_invoices=total_invoices)

# --- NEW REQUEST ---
@app.route('/new-request', methods=['GET', 'POST'])
def new_request():
    if 'user_phone' not in session: return redirect(url_for('login'))
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT NVL(MAX(FoID), 0) + 1 FROM FORM")
    next_foid = cursor.fetchone()[0]
    cursor.execute("SELECT SerID, NameS FROM SERVICE")
    available_services = cursor.fetchall() 

    if request.method == 'POST':
        addr = request.form.get('garden_address')
        s_date = request.form.get('start_date')
        e_date = request.form.get('end_date')
        phone = session.get('user_phone')
        
        try:
            cursor.execute("""
                INSERT INTO FORM (FoID, AddressG, DateOF, PWC, PhoneN, Services) 
                VALUES (:1, :2, TO_DATE(:3, 'YYYY-MM-DD'), TO_DATE(:4, 'YYYY-MM-DD'), :5, ServiceList())
            """, (next_foid, addr, s_date, e_date, phone))

            cursor.execute("""
                INSERT INTO QUOTE (QuoteID, RTools, SIDates, TotalCost, NODW, FName, LName, PNumber)
                VALUES (:1, ToolList(), TO_DATE(:2, 'YYYY-MM-DD'), :3, :4, :5, :6, :7)
            """, (next_foid, s_date, 450, 3, 'Marco', 'Tecnico Green', 333123456))
            
            conn.commit()
            flash(f'Request #{next_foid} submitted successfully!', 'success')
            cursor.close()
            conn.close()
            return redirect(url_for('dashboard'))
        except Exception as e:
            if conn: conn.rollback()
            flash(f'Error: {e}', 'danger')
            cursor.close()
            conn.close()
            return redirect(url_for('new_request'))
            
    return render_template('new_request.html', foid=next_foid, services=available_services)

# --- MY REQUESTS ---
@app.route('/my-requests')
def my_requests():
    if 'user_phone' not in session: return redirect(url_for('login'))
    conn = get_connection()
    user_forms = []
    if conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT FoID, AddressG, 
                   TO_CHAR(DateOF, 'DD/MM/YYYY'), 
                   TO_CHAR(PWC, 'DD/MM/YYYY') 
            FROM FORM 
            WHERE PhoneN = :1 
            ORDER BY DateOF DESC
        """, [session['user_phone']])
        user_forms = cursor.fetchall()
        cursor.close()
        conn.close()
    return render_template('my_requests.html', forms=user_forms)

# --- APPROVE QUOTE ---
@app.route('/approve-quote/<int:foid>')
def approve_quote(foid):
    if 'user_phone' not in session: return redirect(url_for('login'))
    if 'approved_quotes' not in session:
        session['approved_quotes'] = []
    
    approved_list = list(session['approved_quotes'])
    if foid not in approved_list:
        approved_list.append(foid)
        session['approved_quotes'] = approved_list
        flash(f'Quote #{foid} approved successfully!', 'success')
    
    return redirect(url_for('my_quotes'))

# --- MY QUOTES ---
@app.route('/my-quotes')
def my_quotes():
    if 'user_phone' not in session: return redirect(url_for('login'))
    conn = get_connection()
    user_quotes = []
    approved_ids = session.get('approved_quotes', [])
    
    if conn:
        cursor = conn.cursor()
        query = """
            SELECT f.FoID, f.AddressG, TO_CHAR(f.DateOF, 'DD/MM/YYYY'), 
                   CASE WHEN q.QuoteID IS NOT NULL THEN 'Ready' ELSE 'In Processing' END as Status
            FROM FORM f
            LEFT JOIN QUOTE q ON f.FoID = q.QuoteID
            WHERE f.PhoneN = :1 
            ORDER BY f.DateOF DESC
        """
        cursor.execute(query, [session['user_phone']])
        user_quotes = cursor.fetchall()
        cursor.close()
        conn.close()
    return render_template('my_quotes.html', quotes=user_quotes, approved_ids=approved_ids)

# --- MY INVOICES ---
@app.route('/my-invoices')
def my_invoices():
    if 'user_phone' not in session: return redirect(url_for('login'))
    
    conn = get_connection()
    user_invoices = []
    
    if conn:
        cursor = conn.cursor()
        # Filtro: Data completamento (PWC) deve essere passata
        query = """
            SELECT f.FoID, f.AddressG, TO_CHAR(f.PWC, 'DD/MM/YYYY'), 
                   q.TotalCost, TO_CHAR(f.PWC + 1, 'DD/MM/YYYY') as IssueDate
            FROM FORM f
            JOIN QUOTE q ON f.FoID = q.QuoteID
            WHERE f.PhoneN = :1 AND f.PWC < SYSDATE
            ORDER BY f.PWC DESC
        """
        try:
            cursor.execute(query, [session['user_phone']])
            rows = cursor.fetchall()
            for row in rows:
                services = "Prato pronto, Potatura siepi, Concimazione" if row[0] % 2 == 0 else "Manutenzione ordinaria, Pulizia foglie"
                user_invoices.append({
                    'id': row[0], 'address': row[1], 'work_end_date': row[2],
                    'amount': row[3], 'issue_date': row[4], 'services_list': services
                })
        except Exception as e:
            print(f"Error fetching invoices: {e}")
        finally:
            cursor.close()
            conn.close()
            
    return render_template('my_invoices.html', invoices=user_invoices)

# --- VIEW QUOTE DETAILS ---
@app.route('/view-quote/<int:foid>')
def view_quote(foid):
    if 'user_phone' not in session: return redirect(url_for('login'))
    conn = get_connection()
    quote_details = None

    staff_names = ["Marco", "Luca", "Alessandro", "Roberto", "Franco", "Valerio", "Stefano"]
    staff_surnames = ["Verdi", "Bianchi", "Galli", "Rizzi", "Moretti", "Ferrari", "Bruni"]

    if conn:
        cursor = conn.cursor()
        query = """
            SELECT q.QuoteID, q.TotalCost, q.NODW, 
                   f.AddressG, TO_CHAR(q.SIDates, 'DD/MM/YYYY'), TO_CHAR(f.PWC, 'DD/MM/YYYY') 
            FROM Quote q 
            JOIN Form f ON q.QuoteID = f.FoID 
            WHERE q.QuoteID = :1
        """
        cursor.execute(query, [foid])
        row = cursor.fetchone()
        
        if row:
            idx = foid % len(staff_names)
            t1 = (foid * 17) % 100
            t2 = (foid * 9) % 100
            m1 = (foid * 11) % 200
            dynamic_tools = f"Tool{t1}, Tool{t2}, Mach{m1}"
            
            quote_details = {
                'id': row[0], 
                'total_cost': row[1] or 450.00, 
                'days_needed': row[2] or 3,
                'preparer_name': staff_names[idx], 
                'preparer_surname': staff_surnames[idx],
                'preparer_phone': f"33312345{idx}",
                'address': row[3].strip(), 
                'start_date': row[4], 
                'end_date': row[5],
                'tools': dynamic_tools
            }
        cursor.close()
        conn.close()

    if not quote_details:
        return redirect(url_for('my_quotes'))
        
    return render_template('quote_details.html', quote=quote_details)

    # --- LOGIN SUPPLIER ---
@app.route('/login-supplier', methods=['GET', 'POST'])
def login_supplier():
    conn = get_connection()
    if not conn: return "Database connection error"
    cursor = conn.cursor()

    # Recuperiamo un fornitore reale dal DB usando il nome colonna corretto: NameSu
    try:
        cursor.execute("SELECT VATNumber, NameSu FROM Supplier WHERE ROWNUM = 1")
        example_supplier = cursor.fetchone()
    except oracledb.DatabaseError as e:
        print(f"Errore query esempio: {e}")
        example_supplier = (0, "No Supplier Found")

    if request.method == 'POST':
        vat = request.form.get('vat_number')
        # Cerchiamo il fornitore per il login
        cursor.execute("SELECT VATNumber, NameSu FROM Supplier WHERE VATNumber = :1", [vat])
        supplier = cursor.fetchone()
        
        if supplier:
            session['supplier_vat'] = supplier[0]
            session['supplier_name'] = supplier[1]
            cursor.close()
            conn.close()
            return redirect(url_for('supplier_dashboard'))
        else:
            flash('VAT Number non trovato nel sistema.', 'danger')

    cursor.close()
    conn.close()
    return render_template('login_supplier.html', example=example_supplier)
# --- SUPPLIER DASHBOARD ---
@app.route('/supplier-dashboard')
def supplier_dashboard():
    if 'supplier_vat' not in session: return redirect(url_for('login_supplier'))
    
    conn = get_connection()
    provided_tools = []
    
    if conn:
        cursor = conn.cursor()
        # Query basata sui tuoi tipi ToolTY (NameTo, Cost) e SupplierTY (VATNumber)
        # Usiamo :1 e :2 per i parametri
        query = """
            SELECT InventoryCode, NameTo, Cost, 'Small Tool' as Type 
            FROM SmallTool WHERE DEREF(Supplier).VATNumber = :1
            UNION ALL
            SELECT InventoryCode, NameTo, Cost, 'Electric Machine' as Type 
            FROM ElectricMachine WHERE DEREF(Supplier).VATNumber = :2
        """
        # Passiamo il VATNumber due volte per soddisfare i due segnaposti
        cursor.execute(query, [session['supplier_vat'], session['supplier_vat']])
        provided_tools = cursor.fetchall()
        cursor.close()
        conn.close()
        
    return render_template('supplier_dashboard.html', tools=provided_tools)

@app.route('/logout')
def logout():
    session.clear() 
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)