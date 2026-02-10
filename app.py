from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
from database import get_db_connection, init_db
from datetime import datetime, timedelta
from flask import jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import functools

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'

# Initialize database
init_db()

# Login required decorator
def login_required(role='user'):
    def decorator(view):
        @functools.wraps(view)
        def wrapped_view(**kwargs):
            if 'user_id' not in session:
                flash('Please log in to access this page.')
                return redirect(url_for('login'))
            
            if role == 'admin' and session.get('user_role') != 'admin':
                flash('Admin access required.')
                return redirect(url_for('index'))
                
            return view(**kwargs)
        return wrapped_view
    return decorator

# Update wishlist count before each request
@app.before_request
def update_wishlist_count():
    if 'user_id' in session:
        conn = get_db_connection()
        wishlist_count = conn.execute(
            'SELECT COUNT(*) FROM wishlist WHERE user_id = ?',
            (session['user_id'],)
        ).fetchone()[0]
        conn.close()
        session['wishlist_count'] = wishlist_count

# User Registration
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        
        conn = get_db_connection()
        existing_user = conn.execute(
            'SELECT id FROM users WHERE username = ? OR email = ?', 
            (username, email)
        ).fetchone()
        
        if existing_user:
            flash('Username or email already exists!')
            conn.close()
            return render_template('register.html')
        
        password_hash = generate_password_hash(password)
        conn.execute(
            'INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)',
            (username, email, password_hash)
        )
        conn.commit()
        conn.close()
        
        flash('Registration successful! Please log in.')
        return redirect(url_for('login'))
    
    return render_template('register.html')

# User Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        user = conn.execute(
            'SELECT * FROM users WHERE username = ?', (username,)
        ).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['user_role'] = user['role']
            flash(f'Welcome back, {user["username"]}!')
            
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password!')
    
    return render_template('login.html')

# Logout
@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.')
    return redirect(url_for('index'))

# Admin Dashboard
@app.route('/admin/dashboard')
@login_required(role='admin')
def admin_dashboard():
    conn = get_db_connection()
    
    # Get statistics
    total_products = conn.execute('SELECT COUNT(*) FROM products').fetchone()[0]
    total_orders = conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
    total_users = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    total_revenue = conn.execute('SELECT SUM(total_amount) FROM orders WHERE payment_status = "Paid"').fetchone()[0] or 0
    
    # Recent orders
    recent_orders = conn.execute('''
        SELECT * FROM orders ORDER BY order_date DESC LIMIT 5
    ''').fetchall()
    
    conn.close()
    
    return render_template('admin_dashboard.html',
                         total_products=total_products,
                         total_orders=total_orders,
                         total_users=total_users,
                         total_revenue=total_revenue,
                         recent_orders=recent_orders)

# Wishlist routes
@app.route('/wishlist')
@login_required()
def wishlist():
    conn = get_db_connection()
    wishlist_items = conn.execute('''
        SELECT p.* FROM products p
        JOIN wishlist w ON p.id = w.product_id
        WHERE w.user_id = ?
    ''', (session['user_id'],)).fetchall()
    conn.close()
    
    return render_template('wishlist.html', wishlist_items=wishlist_items)

@app.route('/add_to_wishlist/<int:product_id>')
@login_required()
def add_to_wishlist(product_id):
    conn = get_db_connection()
    
    # Check if already in wishlist
    existing = conn.execute(
        'SELECT id FROM wishlist WHERE user_id = ? AND product_id = ?',
        (session['user_id'], product_id)
    ).fetchone()
    
    if not existing:
        conn.execute(
            'INSERT INTO wishlist (user_id, product_id) VALUES (?, ?)',
            (session['user_id'], product_id)
        )
        conn.commit()
        flash('Product added to wishlist!')
    else:
        flash('Product already in wishlist!')
    
    conn.close()
    return redirect(request.referrer or url_for('index'))

@app.route('/remove_from_wishlist/<int:product_id>')
@login_required()
def remove_from_wishlist(product_id):
    conn = get_db_connection()
    conn.execute(
        'DELETE FROM wishlist WHERE user_id = ? AND product_id = ?',
        (session['user_id'], product_id)
    )
    conn.commit()
    conn.close()
    
    flash('Product removed from wishlist!')
    return redirect(request.referrer or url_for('wishlist'))

# User orders and order management
@app.route('/my_orders')
@login_required()
def my_orders():
    conn = get_db_connection()
    
    # Simple fix: Get orders by user_id directly
    orders = conn.execute('''
        SELECT o.* FROM orders o
        JOIN users u ON o.customer_email = u.email 
        WHERE u.id = ?
        ORDER BY o.order_date DESC
    ''', (session['user_id'],)).fetchall()
    
    conn.close()
    return render_template('my_orders.html', orders=orders)

@app.route('/cancel_order/<int:order_id>')
@login_required()
def cancel_order(order_id):
    conn = get_db_connection()
    
    # Check if order belongs to user and is cancellable
    order = conn.execute('''
        SELECT * FROM orders 
        WHERE id = ? AND customer_email = (SELECT email FROM users WHERE id = ?)
        AND payment_status = 'Pending'
    ''', (order_id, session['user_id'])).fetchone()
    
    if order:
        # Restore product stock
        order_items = conn.execute(
            'SELECT * FROM order_items WHERE order_id = ?', (order_id,)
        ).fetchall()
        
        for item in order_items:
            conn.execute(
                'UPDATE products SET stock = stock + ? WHERE id = ?',
                (item['quantity'], item['product_id'])
            )
        
        # Delete order items and order
        conn.execute('DELETE FROM order_items WHERE order_id = ?', (order_id,))
        conn.execute('DELETE FROM orders WHERE id = ?', (order_id,))
        conn.commit()
        flash('Order cancelled successfully!')
    else:
        flash('Cannot cancel this order!')
    
    conn.close()
    return redirect(url_for('my_orders'))

@app.route('/return_order/<int:order_id>', methods=['POST'])
@login_required()
def return_order(order_id):
    reason = request.form.get('reason', '')
    
    conn = get_db_connection()
    
    # Check if order can be returned (delivered within 30 days)
    order = conn.execute('''
        SELECT * FROM orders 
        WHERE id = ? AND customer_email = (SELECT email FROM users WHERE id = ?)
        AND delivery_status = 'Delivered'
        AND DATE(order_date) >= DATE('now', '-30 days')
    ''', (order_id, session['user_id'])).fetchone()
    
    if order:
        # Update order status
        conn.execute(
            'UPDATE orders SET delivery_status = "Return Requested" WHERE id = ?',
            (order_id,)
        )
        conn.commit()
        flash('Return request submitted successfully!')
    else:
        flash('Cannot return this order!')
    
    conn.close()
    return redirect(url_for('my_orders'))

# One-time migration to add payment_status column if missing
def migrate_add_payment_status():
    conn = get_db_connection()
    try:
        conn.execute("ALTER TABLE orders ADD COLUMN payment_status TEXT NOT NULL DEFAULT 'Pending';")
        conn.commit()
    except sqlite3.OperationalError as e:
        # Column already exists or other error
        pass
    conn.close()

migrate_add_payment_status()

# Add one-time migration to add delivery_status column if missing
def migrate_add_delivery_status():
    conn = get_db_connection()
    try:
        conn.execute("ALTER TABLE orders ADD COLUMN delivery_status TEXT NOT NULL DEFAULT 'Not Delivered';")
        conn.commit()
    except sqlite3.OperationalError:
        # Column already exists or other error
        pass
    conn.close()

migrate_add_delivery_status()

# Edit order status route
@app.route('/admin/order/edit/<int:order_id>', methods=['GET', 'POST'])
@login_required(role='admin') 
def edit_order(order_id):
    conn = get_db_connection()
    order = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
    if request.method == 'POST':
        payment_status = request.form['payment_status']
        delivery_status = request.form['delivery_status']
        conn.execute('UPDATE orders SET payment_status = ?, delivery_status = ? WHERE id = ?', 
                    (payment_status, delivery_status, order_id))
        conn.commit()
        conn.close()
        flash('Order status updated!')
        return redirect(url_for('manage_orders'))
    conn.close()
    return render_template('edit_order.html', order=order)

# Home page
@app.route('/')
def index():
    conn = get_db_connection()
    products = conn.execute('SELECT * FROM products LIMIT 8').fetchall()
    categories = conn.execute('SELECT * FROM categories').fetchall()
    conn.close()
    return render_template('index.html', products=products, categories=categories)

# Product catalog
@app.route('/catalog')
def catalog():
    category_id = request.args.get('category_id', type=int)
    conn = get_db_connection()
    
    if category_id:
        products = conn.execute('SELECT * FROM products WHERE category_id = ?', (category_id,)).fetchall()
    else:
        products = conn.execute('SELECT * FROM products').fetchall()
    
    categories = conn.execute('SELECT * FROM categories').fetchall()
    conn.close()
    return render_template('catalog.html', products=products, categories=categories, selected_category=category_id)

# Product detail
@app.route('/product/<int:product_id>')
def product_detail(product_id):
    conn = get_db_connection()
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    
    if product is None:
        conn.close()
        flash('Product not found!')
        return redirect(url_for('catalog'))
    
    # Get related products (same category, excluding current product)
    related_products = conn.execute('''
        SELECT * FROM products 
        WHERE category_id = ? AND id != ? 
        LIMIT 4
    ''', (product['category_id'], product_id)).fetchall()
    
    categories = conn.execute('SELECT * FROM categories').fetchall()
    conn.close()
    
    return render_template('product_detail.html', 
                         product=product, 
                         categories=categories,
                         related_products=related_products)

# Add to cart
@app.route('/add_to_cart', methods=['POST'])
@login_required()
def add_to_cart():
    product_id = int(request.form['product_id'])
    quantity = int(request.form['quantity'])
    
    conn = get_db_connection()
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    conn.close()
    
    if product is None:
        flash('Product not found!')
        return redirect(url_for('catalog'))
    
    # Initialize cart in session if not exists
    if 'cart' not in session:
        session['cart'] = {}
    
    cart = session['cart']
    
    # Add product to cart or update quantity
    if str(product_id) in cart:
        cart[str(product_id)] += quantity
    else:
        cart[str(product_id)] = quantity
    
    session['cart'] = cart
    flash(f'{product["name"]} added to cart!')
    
    return redirect(request.referrer or url_for('catalog'))

# View cart
@app.route('/cart')
@login_required()
def view_cart():
    cart = session.get('cart', {})
    cart_items = []
    total = 0
    
    if cart:
        conn = get_db_connection()
        product_ids = list(cart.keys())
        placeholders = ','.join('?' * len(product_ids))
        products = conn.execute(f'SELECT * FROM products WHERE id IN ({placeholders})', product_ids).fetchall()
        conn.close()
        
        for product in products:
            quantity = cart[str(product['id'])]
            item_total = product['price'] * quantity
            cart_items.append({
                'id': product['id'],
                'name': product['name'],
                'price': product['price'],
                'quantity': quantity,
                'total': item_total,
                'image_url': product['image_url'],
                'stock': product['stock']
            })
            total += item_total
    
    return render_template('cart.html', cart_items=cart_items, total=total)

# Update cart
@app.route('/update_cart', methods=['POST'])
@login_required()
def update_cart():
    cart = session.get('cart', {})
    
    for key in request.form:
        if key.startswith('quantity_'):
            product_id = key.replace('quantity_', '')
            quantity = int(request.form[key])
            
            if quantity <= 0:
                if product_id in cart:
                    del cart[product_id]
            else:
                cart[product_id] = quantity
    
    session['cart'] = cart
    flash('Cart updated!')
    return redirect(url_for('view_cart'))

# Remove from cart
@app.route('/remove_from_cart/<int:product_id>')
@login_required()
def remove_from_cart(product_id):
    cart = session.get('cart', {})
    
    if str(product_id) in cart:
        del cart[str(product_id)]
        session['cart'] = cart
        flash('Item removed from cart!')
    
    return redirect(url_for('view_cart'))

# Checkout
@app.route('/checkout', methods=['GET', 'POST'])
@login_required()
def checkout():
    cart = session.get('cart', {})
    
    if not cart:
        flash('Your cart is empty!')
        return redirect(url_for('catalog'))
    
    if request.method == 'POST':
        # Initialize connection FIRST
        conn = get_db_connection()
        
        # Process order
        name = request.form['name']
        user = conn.execute('SELECT email FROM users WHERE id = ?', (session['user_id'],)).fetchone()
        email = user['email']  # Use account email instead of form input
        address = request.form['address']
        payment_method = request.form['payment_method']

        # Calculate total
        product_ids = list(cart.keys())
        placeholders = ','.join('?' * len(product_ids))
        products = conn.execute(f'SELECT * FROM products WHERE id IN ({placeholders})', product_ids).fetchall()

        total = 0
        for product in products:
            total += product['price'] * cart[str(product['id'])]

        # Determine payment status
        prepaid_methods = ['Credit Card', 'PayPal', 'Google Pay', 'UPI']
        payment_status = 'Paid' if payment_method in prepaid_methods else 'Pending'
        # Create order
        order_id = conn.execute('INSERT INTO orders (customer_name, customer_email, customer_address, total_amount, payment_method, payment_status) VALUES (?, ?, ?, ?, ?, ?)',
            (name, email, address, total, payment_method, payment_status)).lastrowid
        # Create order items
        for product in products:
            conn.execute('INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)',
                (order_id, product['id'], cart[str(product['id'])], product['price']))
            # Update stock
            conn.execute('UPDATE products SET stock = stock - ? WHERE id = ?', 
                (cart[str(product['id'])], product['id']))
        conn.commit()
        conn.close()
        # Clear cart
        session.pop('cart', None)
        flash('Order placed successfully!')
        return redirect(url_for('invoice', order_id=order_id))
    
    # For GET request, show checkout form
    cart_items = []
    total = 0
    
    if cart:
        conn = get_db_connection()
        product_ids = list(cart.keys())
        placeholders = ','.join('?' * len(product_ids))
        products = conn.execute(f'SELECT * FROM products WHERE id IN ({placeholders})', product_ids).fetchall()
        conn.close()
        
        for product in products:
            quantity = cart[str(product['id'])]
            item_total = product['price'] * quantity
            cart_items.append({
                'id': product['id'],
                'name': product['name'],
                'price': product['price'],
                'quantity': quantity,
                'total': item_total
            })
            total += item_total
    
    return render_template('checkout.html', cart_items=cart_items, total=total)

# Invoice
@app.route('/invoice/<int:order_id>')
def invoice(order_id):
    conn = get_db_connection()
    order = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
    order_items = conn.execute('''SELECT oi.*, p.name 
                                 FROM order_items oi 
                                 JOIN products p ON oi.product_id = p.id 
                                 WHERE oi.order_id = ?''', (order_id,)).fetchall()
    conn.close()
    
    if order is None:
        flash('Order not found!')
        return redirect(url_for('index'))
    
    return render_template('invoice.html', order=order, order_items=order_items)

# CRUD Operations for Categories
@app.route('/admin/categories')
@login_required(role='admin') 
def manage_categories():
    conn = get_db_connection()
    categories = conn.execute('SELECT * FROM categories ORDER BY name').fetchall()
    conn.close()
    return render_template('manage_categories.html', categories=categories)

@app.route('/admin/category/add', methods=['GET', 'POST'])
@login_required(role='admin') 
def add_category():
    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        
        if not name:
            flash('Category name is required!')
            return render_template('add_edit_category.html')
        
        conn = get_db_connection()
        try:
            conn.execute('INSERT INTO categories (name, description) VALUES (?, ?)', 
                        (name, description))
            conn.commit()
            flash('Category added successfully!')
            return redirect(url_for('manage_categories'))
        except sqlite3.IntegrityError:
            flash('Category name already exists!')
            return render_template('add_edit_category.html')
        finally:
            conn.close()
    
    return render_template('add_edit_category.html')

@app.route('/admin/category/edit/<int:category_id>', methods=['GET', 'POST'])
@login_required(role='admin') 
def edit_category(category_id):
    conn = get_db_connection()
    
    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        
        if not name:
            flash('Category name is required!')
            category = conn.execute('SELECT * FROM categories WHERE id = ?', (category_id,)).fetchone()
            conn.close()
            return render_template('add_edit_category.html', category=category)
        
        try:
            conn.execute('UPDATE categories SET name = ?, description = ? WHERE id = ?', 
                        (name, description, category_id))
            conn.commit()
            conn.close()
            flash('Category updated successfully!')
            return redirect(url_for('manage_categories'))
        except sqlite3.IntegrityError:
            flash('Category name already exists!')
            category = conn.execute('SELECT * FROM categories WHERE id = ?', (category_id,)).fetchone()
            conn.close()
            return render_template('add_edit_category.html', category=category)
    
    category = conn.execute('SELECT * FROM categories WHERE id = ?', (category_id,)).fetchone()
    products_count = conn.execute('SELECT COUNT(*) as count FROM products WHERE category_id = ?', (category_id,)).fetchone()['count']
    conn.close()
    
    if category is None:
        flash('Category not found!')
        return redirect(url_for('manage_categories'))
    
    return render_template('add_edit_category.html', category=category, products_count=products_count)

@app.route('/admin/category/delete/<int:category_id>')
@login_required(role='admin') 
def delete_category(category_id):
    conn = get_db_connection()
    
    # Check if category has products
    products_count = conn.execute('SELECT COUNT(*) as count FROM products WHERE category_id = ?', 
                                 (category_id,)).fetchone()['count']
    
    if products_count > 0:
        flash('Cannot delete category with products! Please reassign or delete products first.')
        return redirect(url_for('manage_categories'))
    
    conn.execute('DELETE FROM categories WHERE id = ?', (category_id,))
    conn.commit()
    conn.close()
    
    flash('Category deleted successfully!')
    return redirect(url_for('manage_categories'))

# CRUD Operations for Products
@app.route('/admin/products')
@login_required(role='admin') 
def admin_products():
    conn = get_db_connection()
    products = conn.execute('''SELECT p.*, c.name as category_name 
                             FROM products p 
                             LEFT JOIN categories c ON p.category_id = c.id
                             ORDER BY p.name''').fetchall()
    conn.close()
    return render_template('manage_products.html', products=products)

@app.route('/admin/product/add', methods=['GET', 'POST'])
@login_required(role='admin') 
def add_product():
    conn = get_db_connection()
    categories = conn.execute('SELECT * FROM categories ORDER BY name').fetchall()
    
    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        price = float(request.form['price'])
        stock = int(request.form['stock'])
        category_id = int(request.form['category_id']) if request.form['category_id'] else None
        image_url = '/static/images/placeholder.jpg'
        image_file = request.files.get('image_file')
        if image_file and image_file.filename:
            import os
            image_path = os.path.join('static/images', image_file.filename)
            image_file.save(image_path)
            image_url = '/' + image_path.replace('\\', '/').replace(os.sep, '/')
        conn.execute('''
            INSERT INTO products (name, description, price, stock, category_id, image_url) 
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (name, description, price, stock, category_id, image_url))
        conn.commit()
        conn.close()
        flash('Product added successfully!')
        return redirect(url_for('admin_products'))
    
    conn.close()
    return render_template('add_edit_product.html', categories=categories)

@app.route('/admin/product/edit/<int:product_id>', methods=['GET', 'POST'])
@login_required(role='admin') 
def edit_product(product_id):
    conn = get_db_connection()
    categories = conn.execute('SELECT * FROM categories ORDER BY name').fetchall()
    
    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        price = float(request.form['price'])
        stock = int(request.form['stock'])
        category_id = int(request.form['category_id']) if request.form['category_id'] else None
        image_url = request.form.get('image_url', '')
        image_file = request.files.get('image_file')
        if image_file and image_file.filename:
            import os
            image_path = os.path.join('static/images', image_file.filename)
            image_file.save(image_path)
            image_url = '/' + image_path.replace('\\', '/').replace(os.sep, '/')
        elif not image_url:
            image_url = '/static/images/placeholder.jpg'
        conn.execute('''
            UPDATE products 
            SET name = ?, description = ?, price = ?, stock = ?, category_id = ?, image_url = ? 
            WHERE id = ?
        ''', (name, description, price, stock, category_id, image_url, product_id))
        conn.commit()
        conn.close()
        flash('Product updated successfully!')
        return redirect(url_for('admin_products'))
    
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    conn.close()
    
    if product is None:
        flash('Product not found!')
        return redirect(url_for('admin_products'))
    
    return render_template('add_edit_product.html', product=product, categories=categories)

@app.route('/admin/product/delete/<int:product_id>')
@login_required(role='admin') 
def delete_product(product_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    
    flash('Product deleted successfully!')
    return redirect(url_for('admin_products'))

# Order Management
@app.route('/admin/orders')
@login_required(role='admin') 
def manage_orders():
    conn = get_db_connection()
    orders = conn.execute('SELECT * FROM orders ORDER BY order_date DESC').fetchall()
    conn.close()
    return render_template('manage_orders.html', orders=orders)

# Delete order route
@app.route('/admin/order/delete/<int:order_id>')
@login_required(role='admin') 
def delete_order(order_id):
    conn = get_db_connection()
    # Delete order items first
    conn.execute('DELETE FROM order_items WHERE order_id = ?', (order_id,))
    # Delete the order itself
    conn.execute('DELETE FROM orders WHERE id = ?', (order_id,))
    conn.commit()
    conn.close()
    flash('Order deleted successfully!')
    return redirect(url_for('manage_orders'))

# Purchase History Dashboard
@app.route('/admin/purchase-history')
@login_required(role='admin') 
def purchase_history():
    # Get filter parameters
    period = request.args.get('period', 'all')
    search_query = request.args.get('search', '')
    status_filter = request.args.get('status', 'all')
    delivery_filter = request.args.get('delivery', 'all')

    conn = get_db_connection()

    # Build query based on filters
    query = '''SELECT o.*, COUNT(oi.id) as item_count 
               FROM orders o 
               LEFT JOIN order_items oi ON o.id = oi.order_id'''
    params = []

    where_conditions = []

    # Search filter
    if search_query:
        where_conditions.append('(o.customer_name LIKE ? OR o.customer_email LIKE ?)')
        params.extend([f'%{search_query}%', f'%{search_query}%'])

    # Status filter (payment)
    if status_filter != 'all':
        where_conditions.append('o.payment_status = ?')
        params.append(status_filter)

    # Delivery filter (new)
    if delivery_filter != 'all':
        where_conditions.append('o.delivery_status = ?')
        params.append(delivery_filter)

    # Date period filter
    if period != 'all':
        today = datetime.now().date()
        if period == 'today':
            start_date = today
        elif period == 'week':
            start_date = today - timedelta(days=7)
        elif period == 'month':
            start_date = today - timedelta(days=30)
        elif period == 'year':
            start_date = today - timedelta(days=365)
        elif period.startswith('month_'):
            # Specific month filter (e.g., month_2024-01)
            year_month = period.replace('month_', '')
            try:
                year, month = year_month.split('-')
                start_date = datetime(int(year), int(month), 1).date()
                end_date = datetime(int(year), int(month) + 1, 1).date() if int(month) < 12 else datetime(int(year) + 1, 1, 1).date()
                where_conditions.append('o.order_date >= ? AND o.order_date < ?')
                params.extend([start_date, end_date])
                period = 'custom'
            except:
                pass

        if period in ['today', 'week', 'month', 'year']:
            where_conditions.append('o.order_date >= ?')
            params.append(start_date)

    # Add WHERE clause if needed
    if where_conditions:
        query += ' WHERE ' + ' AND '.join(where_conditions)

    query += ' GROUP BY o.id ORDER BY o.order_date DESC'

    orders = conn.execute(query, params).fetchall()
    
    # Get statistics
    total_orders = len(orders)
    total_revenue = sum(order['total_amount'] for order in orders)
    pending_orders = sum(1 for order in orders if order['payment_status'] == 'Pending')
    dispatched_orders = sum(1 for order in orders if order['payment_status'] == 'Dispatched')
    paid_orders = sum(1 for order in orders if order['payment_status'] == 'Paid')
    delivered_count = sum(
        1 for order in orders
        if ('delivery_status' in order.keys()) and (order['delivery_status'] == 'Delivered')
    )
    conn.close()

    return render_template('purchase_history.html', 
                         orders=orders,
                         period=period,
                         search_query=search_query,
                         status_filter=status_filter,
                         delivery_filter=delivery_filter,
                         total_orders=total_orders,
                         total_revenue=total_revenue,
                         pending_orders=pending_orders,
                         dispatched_orders=dispatched_orders,
                         paid_orders=paid_orders,
                         delivered_count=delivered_count,
                         datetime=datetime)

# Order Details
@app.route('/admin/order/<int:order_id>')
@login_required(role='admin') 
def order_details(order_id):
    conn = get_db_connection()
    
    order = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
    order_items = conn.execute('''SELECT oi.*, p.name, p.image_url 
                                 FROM order_items oi 
                                 JOIN products p ON oi.product_id = p.id 
                                 WHERE oi.order_id = ?''', (order_id,)).fetchall()
    
    conn.close()
    
    if order is None:
        flash('Order not found!')
        return redirect(url_for('purchase_history'))
    
    return render_template('order_details.html', order=order, order_items=order_items)

# Update Order Status
@app.route('/admin/order/<int:order_id>/update-status', methods=['POST'])
@login_required(role='admin') 
def update_order_status(order_id):
    # Accept both payment status and/or delivery status from the form
    payment_status = request.form.get('status')
    delivery_status = request.form.get('delivery_status')
    
    conn = get_db_connection()
    
    if payment_status:
        # If status is being set to dispatched, update dispatched date
        if payment_status == 'Dispatched':
            conn.execute('UPDATE orders SET payment_status = ?, dispatched_date = CURRENT_TIMESTAMP WHERE id = ?', 
                        (payment_status, order_id))
        else:
            conn.execute('UPDATE orders SET payment_status = ? WHERE id = ?', (payment_status, order_id))
    
    if delivery_status:
        # Update delivery status (e.g., Not Delivered, Shipped, Delivered)
        conn.execute('UPDATE orders SET delivery_status = ? WHERE id = ?', (delivery_status, order_id))
    
    conn.commit()
    conn.close()
    
    flash_msg = []
    if payment_status:
        flash_msg.append(f'Order payment status updated to {payment_status}')
    if delivery_status:
        flash_msg.append(f'delivery status set to {delivery_status}')
    if flash_msg:
        flash('. '.join(flash_msg) + '!')
    else:
        flash('No changes made.')
    
    # Return to referring page when possible
    return redirect(request.referrer or url_for('order_details', order_id=order_id))

# Sales Analytics
@app.route('/admin/sales-analytics')
@login_required(role='admin') 
def sales_analytics():
    period = request.args.get('period', 'month')
    
    conn = get_db_connection()
    
    # Get sales data for the selected period
    if period == 'day':
        query = '''SELECT DATE(order_date) as date, 
                          COUNT(*) as order_count,
                          SUM(total_amount) as revenue
                   FROM orders 
                   WHERE order_date >= DATE('now', '-30 days')
                   GROUP BY DATE(order_date)
                   ORDER BY date DESC'''
    elif period == 'week':
        query = '''SELECT STRFTIME('%Y-%W', order_date) as week,
                          COUNT(*) as order_count,
                          SUM(total_amount) as revenue
                   FROM orders 
                   WHERE order_date >= DATE('now', '-365 days')
                   GROUP BY STRFTIME('%Y-%W', order_date)
                   ORDER BY week DESC
                   LIMIT 12'''
    else:  # month
        query = '''SELECT STRFTIME('%Y-%m', order_date) as month,
                          COUNT(*) as order_count,
                          SUM(total_amount) as revenue
                   FROM orders 
                   GROUP BY STRFTIME('%Y-%m', order_date)
                   ORDER BY month DESC
                   LIMIT 12'''
    
    sales_data = conn.execute(query).fetchall()
    
    # Get top products
    top_products = conn.execute('''SELECT p.name, SUM(oi.quantity) as total_sold, SUM(oi.quantity * oi.price) as revenue
                                  FROM order_items oi
                                  JOIN products p ON oi.product_id = p.id
                                  JOIN orders o ON oi.order_id = o.id
                                  GROUP BY p.id
                                  ORDER BY total_sold DESC
                                  LIMIT 10''').fetchall()
    
    status_counts = {
        'Pending': 0,
        'Paid': 0
    }
    orders = conn.execute('SELECT payment_status FROM orders').fetchall()
    for order in orders:
        status = order['payment_status']
        if status in status_counts:
            status_counts[status] += 1
    conn.close()
    
    return render_template('sales_analytics.html', 
                         sales_data=sales_data,
                         top_products=top_products,
                         period=period,
                         status_counts=status_counts
    )

@app.route('/search_suggestions')
def search_suggestions():
    """Return product name suggestions for autocomplete."""
    query = request.args.get('q', '').strip()
    suggestions = []
    if query:
        conn = get_db_connection()
        rows = conn.execute(
            "SELECT name FROM products WHERE name LIKE ? LIMIT 8", (f'%{query}%',)
        ).fetchall()
        conn.close()
        suggestions = [row['name'] for row in rows]
    return jsonify(suggestions)

@app.route('/search')
def search():
    """Product search results page."""
    query = request.args.get('q', '').strip()
    products = []
    categories = []
    if query:
        conn = get_db_connection()
        products = conn.execute(
            "SELECT * FROM products WHERE name LIKE ? OR description LIKE ?",
            (f'%{query}%', f'%{query}%')
        ).fetchall()
        categories = conn.execute('SELECT * FROM categories').fetchall()
        conn.close()
    return render_template('search_results.html', products=products, query=query, categories=categories)

if __name__ == '__main__':
    app.run(debug=True)