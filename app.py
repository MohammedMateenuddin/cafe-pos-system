import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
import pandas as pd
from datetime import datetime
import json
import time

# --- CONFIGURATION ---
st.set_page_config(
    page_title="Cool Town Cafe POS",
    page_icon="☕",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- GOOGLE SHEETS CONNECTION ---
@st.cache_resource(show_spinner=False)
def get_gspread_client():
    try:
        try:
            has_secrets = bool(st.secrets)
            if "gcp_service_account" not in st.secrets:
                return None
        except Exception:
            return None
            
        credentials_dict = dict(st.secrets["gcp_service_account"])
        if "private_key" in credentials_dict:
            credentials_dict["private_key"] = credentials_dict["private_key"].replace("\\n", "\n")
        
        scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive"
        ]
        
        creds = Credentials.from_service_account_info(credentials_dict, scopes=scopes)
        client = gspread.authorize(creds)
        return client
    except Exception as e:
        st.error(f"Failed to connect to Google Sheets. Please check your secrets configuration. Error: {e}")
        return None

@st.cache_resource(show_spinner=False)
def get_cached_spreadsheet():
    """Cache the expensive network call to resolve the Google Sheet document"""
    client = get_gspread_client()
    if client:
        try:
            return client.open("Cafe_POS_DB")
        except Exception as e:
            st.error(f"Could not open spreadsheet 'Cafe_POS_DB'. Error: {e}")
    return None

def get_worksheet(sheet_name="Orders"):
    sheet = get_cached_spreadsheet()
    if sheet:
        try:
            # Check if worksheet exists, if not, create it
            try:
                worksheet = sheet.worksheet(sheet_name)
            except gspread.exceptions.WorksheetNotFound:
                worksheet = sheet.add_worksheet(title=sheet_name, rows="1000", cols="20")
                if sheet_name == "Orders":
                    worksheet.append_row(["Timestamp", "Order Details", "Total Amount"])
                elif sheet_name == "Menu":
                    worksheet.append_row(["Item Name", "Price"])
                    # Default items for a new cafe
                    worksheet.append_rows([
                        ["Coffee", "50"],
                        ["Burger", "120"],
                        ["Sandwich", "80"],
                        ["Tea", "30"]
                    ])
            return worksheet
        except Exception as e:
            st.error(f"Could not open worksheet '{sheet_name}'. Error: {e}")
    return None

# --- DATA FETCHING ---
@st.cache_data(show_spinner=False) # Cache indefinitely; manually cleared in settings on edit
def load_menu_from_db():
    ws = get_worksheet("Menu")
    if ws:
        records = ws.get_all_records()
        menu = {}
        for r in records:
            if "Item Name" in r and "Price" in r and r["Item Name"].strip():
                try:
                    menu[r["Item Name"]] = float(r["Price"])
                except ValueError:
                    pass
        return menu
    return {"Coffee": 50, "Tea": 30} # Fallback

@st.cache_data(ttl=300, show_spinner=False) # Cache orders for 5 minutes to make dashboard fast
def get_orders_df():
    ws = get_worksheet("Orders")
    if ws:
        try:
            data = ws.get_all_records()
            if data:
                df = pd.DataFrame(data)
                if "Timestamp" in df.columns:
                    df['Date'] = pd.to_datetime(df['Timestamp'], errors='coerce').dt.date
                if "Total Amount" in df.columns:
                     df["Total Amount"] = pd.to_numeric(df["Total Amount"], errors="coerce").fillna(0)
                return df
        except Exception:
            pass
    return pd.DataFrame()


# --- SESSION STATE ---
if "cart" not in st.session_state:
    st.session_state.cart = {}
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
if "last_order" not in st.session_state:
    st.session_state.last_order = {}
if "is_mobile" not in st.session_state:
    st.session_state.is_mobile = False

# Load Dynamic Menu
MENU = load_menu_from_db()

# --- STYLES ---
st.markdown("""
<style>
    /* Animations */
    @keyframes slideUpFade {
        from { opacity: 0; transform: translateY(20px); }
        to { opacity: 1; transform: translateY(0); }
    }
    @keyframes scaleIn {
        from { opacity: 0; transform: scale(0.95); }
        to { opacity: 1; transform: scale(1); }
    }

    /* Main container styling for modern look */
    .stApp {
        background-color: #f4f6f9;
        font-family: 'Inter', 'Segoe UI', sans-serif;
    }
    
    /* Login Box */
    .login-box {
        background: white;
        padding: 40px;
        border-radius: 20px;
        box-shadow: 0 20px 40px rgba(0,0,0,0.1);
        text-align: center;
        animation: scaleIn 0.5s ease-out;
        margin-top: 10vh;
        border: 1px solid #eef2f6;
    }
    .login-title {
        font-size: 32px;
        font-weight: 900;
        color: #111827;
        margin-bottom: 30px;
        letter-spacing: -0.5px;
    }
    
    /* Professional POS Item Card */
    div.stButton > button {
        border-radius: 12px;
        font-weight: 700;
        transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    }
    div.stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 12px rgba(0,0,0,0.1);
    }
    div.stButton > button:active {
        transform: translateY(0);
    }
    
    /* Item Card custom styling */
    .item-card {
        background: white;
        padding: 24px 20px;
        border-radius: 16px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.03);
        text-align: center;
        margin-bottom: 15px;
        border: 2px solid transparent;
        transition: all 0.2s ease;
        animation: slideUpFade 0.4s ease-out;
        animation-fill-mode: both;
    }
    .item-card:hover {
        transform: translateY(-4px);
        box-shadow: 0 12px 20px rgba(0,0,0,0.08);
        border-color: #3b82f6;
    }
    .item-name {
        font-size: 20px;
        font-weight: 800;
        color: #1f2937;
        margin-bottom: 8px;
    }
    .item-price {
        font-size: 20px;
        color: #10b981;
        font-weight: 800;
        margin-bottom: 15px;
    }
    
    /* Dashboard Cards */
    .kpi-card {
        background: white;
        padding: 24px;
        border-radius: 20px;
        box-shadow: 0 10px 20px rgba(0,0,0,0.04);
        border-left: 6px solid #3b82f6;
        animation: slideUpFade 0.5s ease-out;
        transition: transform 0.2s ease;
    }
    .kpi-card:hover {
        transform: translateY(-4px);
    }
    .kpi-title {
        color: #64748b;
        font-size: 14px;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 1px;
    }
    .kpi-value {
        color: #0f172a;
        font-size: 42px;
        font-weight: 900;
        margin-top: 10px;
        line-height: 1;
    }
    
    /* Cart Styling */
    .cart-container {
        background: white;
        padding: 24px;
        border-radius: 20px;
        box-shadow: 0 12px 30px rgba(0,0,0,0.06);
        border: 1px solid #f1f5f9;
        animation: scaleIn 0.3s ease-out;
    }
    .cart-total {
        font-size: 32px;
        font-weight: 900;
        color: #ef4444;
        text-align: right;
        padding: 20px 0;
        border-top: 2px dashed #e2e8f0;
        margin-top: 15px;
    }
    
    /* --- MOBILE RESPONSIVENESS OVERRIDES --- */
    @media (max-width: 768px) {
        /* Force Streamlit columns to stack vertically */
        [data-testid="column"] {
            width: 100% !important;
            flex: 1 1 100% !important;
            min-width: 100% !important;
            margin-bottom: 1rem;
        }
        
        /* HARD OVERRIDE FOR MOBILE CART COMPONENT ROW */
        div[data-testid="stVerticalBlock"]:has(> div.element-container .cart-row-hook) div[data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-of-type(1) { width: 35% !important; min-width: 35% !important; max-width: 35% !important; flex: none !important; margin-bottom: 0 !important; }
        div[data-testid="stVerticalBlock"]:has(> div.element-container .cart-row-hook) div[data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-of-type(2) { width: 15% !important; min-width: 15% !important; max-width: 15% !important; flex: none !important; margin-bottom: 0 !important; }
        div[data-testid="stVerticalBlock"]:has(> div.element-container .cart-row-hook) div[data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-of-type(3) { width: 10% !important; min-width: 10% !important; max-width: 10% !important; flex: none !important; margin-bottom: 0 !important; }
        div[data-testid="stVerticalBlock"]:has(> div.element-container .cart-row-hook) div[data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-of-type(4) { width: 15% !important; min-width: 15% !important; max-width: 15% !important; flex: none !important; margin-bottom: 0 !important; }
        div[data-testid="stVerticalBlock"]:has(> div.element-container .cart-row-hook) div[data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-of-type(5) { width: 25% !important; min-width: 25% !important; max-width: 25% !important; flex: none !important; text-align: right; overflow: hidden; margin-bottom: 0 !important; }
        
        /* Enlarge touch targets for clumsy fingers */
        div.stButton > button {
            min-height: 55px;  /* Much taller buttons */
            font-size: 18px !important;
        }
        
        /* Make KPI cards stack beautifully */
        .kpi-card {
            margin-bottom: 20px;
        }
        
        /* Maximize the item cards on mobile */
        .item-card {
            padding: 20px 10px;
        }
        .item-name {
            font-size: 22px; 
        }
        
        /* Adjust login screen padding */
        .login-box {
            margin-top: 2vh;
            padding: 20px;
        }
    }
    
    /* Hide Streamlit Branding elements */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    /* --- POS GRID STYLES --- */
    div[data-testid="stVerticalBlock"]:has(> div.element-container:first-child .menu-grid-hook) {
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: wrap !important;
        gap: 10px;
    }
    div[data-testid="stVerticalBlock"]:has(> div.element-container:first-child .menu-grid-hook) > div.element-container:has(div.stButton) {
        /* Default to 3 buttons per row: 33.33% minus gap */
        width: calc(33.33% - 10px) !important;
        flex: 1 1 calc(33.33% - 10px) !important;
        min-width: 90px;
    }
    div[data-testid="stVerticalBlock"]:has(> div.element-container:first-child .menu-grid-hook) div.stButton > button {
        height: 85px;
        white-space: pre-wrap; /* allow multiline text */
        border: 2px solid transparent;
        border-radius: 12px;
        background-color: #ffffff;
        color: #0f172a;
        font-weight: 800;
        font-size: 16px !important;
        box-shadow: 0 4px 6px rgba(0,0,0,0.05);
        transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    }
    div[data-testid="stVerticalBlock"]:has(> div.element-container:first-child .menu-grid-hook) div.stButton > button:hover {
        border-color: #3b82f6;
        transform: translateY(-2px);
        box-shadow: 0 8px 15px rgba(0,0,0,0.1);
    }
    div[data-testid="stVerticalBlock"]:has(> div.element-container:first-child .menu-grid-hook) div.stButton > button:active {
        background-color: #3b82f6;
        color: white;
        transform: scale(0.95);
    }
    .menu-grid-hook {
        display: none;
    }

    /* --- CART ROW PROTECTOR STYLES --- */
    .cart-row-hook { display: none; }
    div[data-testid="stVerticalBlock"]:has(> div.element-container .cart-row-hook) div[data-testid="stHorizontalBlock"] {
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        align-items: center !important;
        gap: 0 !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div.element-container .cart-row-hook) div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {
        min-width: 0 !important;
        margin-bottom: 0 !important;
        padding: 0 2px !important;
    }
    /* Brutalist sizing rules relocated recursively to @media constraints */

    div[data-testid="stVerticalBlock"]:has(> div.element-container .cart-row-hook) div.stButton > button {
        min-height: 40px !important;
        height: 40px !important;
        padding: 0 !important;
    }

</style>
""", unsafe_allow_html=True)

# --- HELPER FUNCTIONS ---
def add_to_cart(item):
    st.session_state.cart[item] = st.session_state.cart.get(item, 0) + 1

def remove_from_cart(item):
    if item in st.session_state.cart:
        if st.session_state.cart[item] > 1:
            st.session_state.cart[item] -= 1
        else:
            del st.session_state.cart[item]

# --- LOGIN PAGE ---
def show_login_page():
    # Inject Custom Login CSS
    st.markdown("""
        <style>
            .login-container {
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                padding-top: 5vh;
                animation: fadeIn 1.2s ease-out;
            }
            .floating-logo {
                font-size: 80px;
                animation: float 3s ease-in-out infinite;
                margin-bottom: -10px;
            }
            .ribbon {
                background-color: #d4a373;
                color: #fff;
                padding: 5px 30px;
                border-radius: 4px;
                font-size: 24px;
                font-weight: bold;
                margin-bottom: 25px;
                box-shadow: 0 4px 6px rgba(0,0,0,0.1);
                text-shadow: 1px 1px 2px rgba(0,0,0,0.2);
            }
            .welcome-title {
                color: #5c4033;
                font-size: 36px;
                font-weight: 800;
                margin-bottom: 5px;
                text-align: center;
            }
            .welcome-subtitle {
                color: #7b5e4a;
                font-size: 20px;
                margin-bottom: 30px;
                text-align: center;
            }
            
            /* Form width constraints */
            div[data-testid="stForm"] {
                border: none !important;
                background: transparent !important;
                padding: 0 !important;
                max-width: 400px;
                margin: 0 auto;
            }
            
            /* Get Started Button Styling - Targeting Primary button specifically */
            div[data-testid="stForm"] button[data-testid="baseButton-primary"] {
                background-color: #658c5a !important; /* Green from the reference */
                color: white !important;
                border-radius: 12px !important;
                height: 55px !important;
                font-size: 20px !important;
                font-weight: 600 !important;
                letter-spacing: 0.5px;
                border: none !important;
                box-shadow: 0 4px 10px rgba(101, 140, 90, 0.4) !important;
                transition: all 0.3s ease !important;
                margin-top: 15px;
            }
            div[data-testid="stForm"] button[data-testid="baseButton-primary"]:hover {
                background-color: #527549 !important;
                transform: translateY(-2px);
                box-shadow: 0 6px 15px rgba(101, 140, 90, 0.5) !important;
            }
            
            /* Hide redundant Streamlit UI Elements */
            div[data-testid="InputInstructions"] {
                display: none !important;
            }
            div[data-testid="stTextInput"] svg {
                display: none !important;
            }

            @keyframes fadeIn {
                0% { opacity: 0; transform: translateY(20px); }
                100% { opacity: 1; transform: translateY(0); }
            }
            @keyframes float {
                0% { transform: translateY(0px); }
                50% { transform: translateY(-10px); }
                100% { transform: translateY(0px); }
            }
        </style>
        
        <div class="login-container">
            <div class="floating-logo">☕</div>
            <div class="ribbon">Cafe POS</div>
            <div class="welcome-title">Welcome to Cafe POS!</div>
            <div class="welcome-subtitle">Easy billing system for your cafe.</div>
        </div>
    """, unsafe_allow_html=True)
    
    # Use padding columns to absolutely crush the central column width
    _, col2, _ = st.columns([1, 2, 1])
    
    with col2:
        with st.form("login_form", border=False):
            username = st.text_input("Username", placeholder="admin")
            password = st.text_input("Password", type="password", placeholder="password")
            
            # Button mimicking "-> Get Started" explicitly marked as primary
            submit = st.form_submit_button("➔ Get Started", use_container_width=True, type="primary")
            
            if submit:
                if username == "admin" and password == "cafe123":
                    st.session_state.authenticated = True
                    st.rerun()
                else:
                    st.error("Incorrect username or password.")

# --- APP ROUTING & LOGIC ---
if not st.session_state.authenticated:
    show_login_page()
else:
    # --- RESPONSIVE NAVIGATION ---
    # --- DEFAULT RESPONSIVE NAVIGATION ---
    st.markdown("<h2 style='text-align: center; color: #1f2937; margin-top: -1rem;'>☕ Cool Town Cafe POS</h2>", unsafe_allow_html=True)
    
    pages = ["🏠 Dashboard", "🛒 Take Order", "📊 Analytics", "📜 Order History", "⚙️ Settings"]
    
    # Unified Sidebar Navigation
    with st.sidebar:
        st.markdown("## ☕ Navigation")
        page = st.radio("Go to:", pages)
        
        st.markdown("---")
        if st.button("🚪 Log Out", use_container_width=True):
            st.session_state.authenticated = False
            st.rerun()

    # ----------------------------------------------------
    # 🏠 PAGE: DASHBOARD (HOME)
    # ----------------------------------------------------
    if page == "🏠 Dashboard":
        st.title("Today's Overview")
        st.markdown(f"*{datetime.now().strftime('%A, %B %d, %Y - %I:%M %p')}*")
        
        df = get_orders_df()
        
        today_rev = 0
        today_orders = 0
        best_item_today = "No Sales Yet"
        
        if not df.empty and 'Date' in df.columns:
            today = datetime.now().date()
            df_today = df[df['Date'] == today]
            
            if not df_today.empty:
                today_orders = len(df_today)
                if 'Total Amount' in df_today.columns:
                    today_rev = df_today['Total Amount'].sum()
                    
                # Calculate best item today
                item_counts = {}
                for detail in df_today["Order Details"]:
                    if not isinstance(detail, str) or not detail.strip(): continue
                    parts = detail.split(", ")
                    for part in parts:
                        if "(x" in part:
                            try:
                                item_name = part.split(" (x")[0].strip()
                                qty = int(part.split(" (x")[1].replace(")", "").strip())
                                item_counts[item_name] = item_counts.get(item_name, 0) + qty
                            except: pass
                
                if item_counts:
                    best_item_today = max(item_counts, key=item_counts.get)
        
        # Display KPI Cards (Responsive 3-Column Grid)
        c1, c2, c3 = st.columns(3)
        
        with c1:
            st.markdown(f"""
            <div class="kpi-card" style="border-left-color: #10b981; margin-bottom: 20px;">
                <div class="kpi-title">Today's Revenue</div>
                <div class="kpi-value">₹{today_rev:,.0f}</div>
            </div>
            """, unsafe_allow_html=True)
            
        with c2:
            st.markdown(f"""
            <div class="kpi-card" style="border-left-color: #3b82f6; margin-bottom: 20px;">
                <div class="kpi-title">Today's Orders</div>
                <div class="kpi-value">{today_orders}</div>
            </div>
            """, unsafe_allow_html=True)
            
        with c3:
            st.markdown(f"""
            <div class="kpi-card" style="border-left-color: #f59e0b; margin-bottom: 20px;">
                <div class="kpi-title">Best Selling Today</div>
                <div class="kpi-value">{best_item_today}</div>
        </div>
            """, unsafe_allow_html=True)
            
        # Spacing
        st.markdown("<br>", unsafe_allow_html=True)
            

    # ----------------------------------------------------
    # 🛒 PAGE: TAKE ORDER (REDESIGNED POS)
    # ----------------------------------------------------
    elif page == "🛒 Take Order":
        # Responsive 2-Column Desktop Split (Stacked on Mobile)
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.markdown("### 🍔 Tap Menu Items")
            
            if not MENU:
                st.warning("Menu is empty! Go to Settings to add items.")
            
            # Next-Gen POS Grid Container
            menu_container = st.container()
            with menu_container:
                st.markdown('<span class="menu-grid-hook"></span>', unsafe_allow_html=True)
                for item, price in MENU.items():
                    if st.button(f"{item}\n₹{price}", key=f"add_{item}", use_container_width=True):
                        add_to_cart(item)
                        st.rerun()

            st.markdown("---")
            if st.session_state.last_order:
                if st.button("🔁 Quick Add: Repeat Last Order", use_container_width=True):
                    st.session_state.cart = st.session_state.last_order.copy()
                    st.rerun()

        with col_right:
            st.markdown("### 🛍️ Current Bill")
            
            st.markdown("<div class='cart-container'>", unsafe_allow_html=True)
            
            if not st.session_state.cart:
                st.info("Tap items above to add to bill.")
                total_amount = 0
            else:
                total_amount = 0
                
                for item, qty in list(st.session_state.cart.items()):
                    # Guard against deleted items remaining in cart
                    if item not in MENU:
                        del st.session_state.cart[item]
                        continue
                        
                    item_total = MENU[item] * qty
                    total_amount += item_total
                    
                    cart_row = st.container()
                    with cart_row:
                        st.markdown('<span class="cart-row-hook"></span>', unsafe_allow_html=True)
                        c_name, c_sub, c_qty, c_add, c_price = st.columns([3.5, 1, 1, 1, 2.5])
                        with c_name:
                            st.markdown(f"<div style='padding-top:10px; font-size:14px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;'><b>{item}</b></div>", unsafe_allow_html=True)
                        with c_sub:
                            if st.button("➖", key=f"sub_{item}", use_container_width=True):
                                remove_from_cart(item)
                                st.rerun()
                        with c_qty:
                            st.markdown(f"<div style='padding-top:10px; text-align:center;'><b>{qty}</b></div>", unsafe_allow_html=True)
                        with c_add:
                            if st.button("➕", key=f"add_cart_{item}", use_container_width=True):
                                add_to_cart(item)
                                st.rerun()
                        with c_price:
                            st.markdown(f"<div style='padding-top:10px; text-align:right;'><b>₹{item_total}</b></div>", unsafe_allow_html=True)
                                
            st.markdown(f"<div class='cart-total'>Total: ₹{total_amount:,.0f}</div>", unsafe_allow_html=True)
            
            # Massive Mobile Action Buttons
            if st.button("💳 COLLECT & SAVE", type="primary", use_container_width=True, disabled=(not st.session_state.cart)):
                ws = get_worksheet("Orders")
                if ws:
                    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                order_details = ", ".join([f"{k} (x{v})" for k, v in st.session_state.cart.items()])
                row = [timestamp, order_details, total_amount]
                
                try:
                    ws.append_row(row)
                    st.success("✅ Order Saved Successfully!")
                    st.balloons()
                    st.session_state.last_order = st.session_state.cart.copy()
                    st.session_state.cart = {}
                    get_orders_df.clear() # Force dashboard to refresh its cache
                    time.sleep(1.5)
                    st.rerun() # Re-runs app and inherently jumps to top
                except Exception as e:
                    st.error(f"Save failed: {e}")
                
        if st.button("🗑️ Clear Cart", use_container_width=True, disabled=(not st.session_state.cart)):
            st.session_state.cart = {}
            st.rerun()
            
        st.markdown("</div>", unsafe_allow_html=True)


    # ----------------------------------------------------
    # 📊 PAGE: ANALYTICS
    # ----------------------------------------------------
    elif page == "📊 Analytics":
        st.title("Business Analytics")
        df = get_orders_df()
        
        if df.empty or 'Total Amount' not in df.columns:
            st.info("No data available to display analytics.")
        else:
            total_orders = len(df)
            total_rev = df['Total Amount'].sum()
            
            st.markdown("### Lifetime Overview")
            st.metric("Total Lifetime Orders", f"{total_orders:,}")
            st.metric("Total Lifetime Revenue", f"₹{total_rev:,.0f}")
            
            st.markdown("---")
            
            # Parse Items
            item_counts = {}
            for detail in df["Order Details"]:
                if not isinstance(detail, str) or not detail.strip(): continue
                for part in detail.split(", "):
                    if "(x" in part:
                        try:
                            name = part.split(" (x")[0].strip()
                            qty = int(part.split(" (x")[1].replace(")", "").strip())
                            item_counts[name] = item_counts.get(name, 0) + qty
                        except: pass
            
            if item_counts:
                st.markdown("### Sales Distribution")
                
                sales_df = pd.DataFrame(list(item_counts.items()), columns=["Item", "Quantity Sold"])
                item_rev = {k: v * MENU.get(k, 0) for k, v in item_counts.items()}
                rev_df = pd.DataFrame(list(item_rev.items()), columns=["Item", "Revenue"])
                
                ch1, ch2 = st.columns(2)
                
                with ch1:
                    st.markdown("**Units Sold per Item**")
                    st.bar_chart(sales_df.set_index("Item"), use_container_width=True)
                
                with ch2:
                    st.markdown("**Revenue Contribution**")
                    st.bar_chart(rev_df.set_index("Item"), use_container_width=True)


    # ----------------------------------------------------
    # 📜 PAGE: ORDER HISTORY
    # ----------------------------------------------------
    elif page == "📜 Order History":
        st.title("Transaction History")
        
        df = get_orders_df()
        if df.empty or 'Date' not in df.columns:
            st.info("No orders recorded yet.")
        else:
            # Filters
            filter_opt = st.radio("Filter by Date:", ["Today", "Yesterday", "All Time"], horizontal=True)
            
            filtered_df = df.copy()
            today = datetime.now().date()
            
            if filter_opt == "Today":
                filtered_df = df[df['Date'] == today]
            elif filter_opt == "Yesterday":
                yesterday = today - pd.Timedelta(days=1)
                filtered_df = df[df['Date'] == yesterday]
                
            if filtered_df.empty:
                st.warning(f"No orders found for {filter_opt}.")
            else:
                # Reverse for latest first
                filtered_df = filtered_df.iloc[::-1].reset_index(drop=True)
                # Drop helper Date column for clean view
                display_df = filtered_df.drop(columns=['Date'])
                
                st.dataframe(
                    display_df,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Total Amount": st.column_config.NumberColumn("Total Amount (₹)", format="₹%d"),
                        "Timestamp": st.column_config.TextColumn("Date & Time")
                    }
                )


    # ----------------------------------------------------
    # ⚙️ PAGE: SETTINGS (MENU MANAGEMENT)
    # ----------------------------------------------------
    elif page == "⚙️ Settings":
        st.title("POS Settings")
        
        st.markdown("### 🍔 Menu Management")
        st.markdown("Add, edit, or remove items from your POS terminal.")
        
        # Build menu dataframe instantly from the cached MENU dictionary
        menu_df = pd.DataFrame(list(MENU.items()), columns=["Item Name", "Price"])
            
        col_list, col_form = st.columns([1.5, 1])
        
        with col_list:
            if menu_df.empty:
                st.info("Menu is currently empty.")
            else:
                st.dataframe(menu_df, use_container_width=True, hide_index=True)
                
            st.markdown("---")
            st.markdown("#### Delete Item")
            del_item = st.selectbox("Select item to remove:", [""] + list(menu_df['Item Name'].values) if not menu_df.empty else [""], key="del_select")
            if st.button("🗑️ Delete Selected Item", type="primary", use_container_width=True) and del_item:
                with st.spinner("Deleting..."):
                    ws_menu = get_worksheet("Menu")
                    if ws_menu:
                        try:
                            # Find row index 
                            cell = ws_menu.find(del_item)
                            if cell:
                                ws_menu.delete_rows(cell.row)
                                st.success(f"Deleted {del_item}! Clearing cache...")
                                load_menu_from_db.clear()
                                time.sleep(1)
                                st.rerun()
                        except Exception as e:
                            st.error(f"Error deleting: {e}")
                    else:
                        st.error("Failed to connect to database.")
                        
        with col_form:
            st.markdown("#### Add New Item")
            with st.form("add_item_form", clear_on_submit=True, border=True):
                new_item_name = st.text_input("Item Name (e.g., Pizza)")
                new_item_price = st.number_input("Price (₹)", min_value=1, value=100)
                submit_new = st.form_submit_button("Add to Menu ➕", use_container_width=True)
                
                if submit_new:
                    if new_item_name:
                        with st.spinner("Saving..."):
                            ws_menu = get_worksheet("Menu")
                            if ws_menu:
                                try:
                                    ws_menu.append_row([new_item_name, float(new_item_price)])
                                    st.success(f"Added {new_item_name}!")
                                    load_menu_from_db.clear()
                                    time.sleep(1)
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Failed to add: {e}")
                            else:
                                st.error("Failed to connect to database.")
                    else:
                        st.warning("Please enter an item name.")
