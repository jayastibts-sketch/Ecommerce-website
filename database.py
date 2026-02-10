# database.py - FIXED VERSION
import sqlite3
from werkzeug.security import generate_password_hash

def init_db():
    conn = sqlite3.connect('ecommerce.db')
    c = conn.cursor()
    
    # ONLY create tables if they don't exist - NO DROP TABLES!
    
    # Create categories table
    c.execute('''CREATE TABLE IF NOT EXISTS categories
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 name TEXT NOT NULL UNIQUE,
                 description TEXT,
                 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Create products table
    c.execute('''CREATE TABLE IF NOT EXISTS products
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 name TEXT NOT NULL,
                 description TEXT,
                 price REAL NOT NULL,
                 stock INTEGER NOT NULL,
                 category_id INTEGER,
                 image_url TEXT,
                 FOREIGN KEY (category_id) REFERENCES categories (id))''')
    
    # Create orders table
    c.execute('''CREATE TABLE IF NOT EXISTS orders
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 customer_name TEXT NOT NULL,
                 customer_email TEXT NOT NULL,
                 customer_address TEXT NOT NULL,
                 total_amount REAL NOT NULL,
                 payment_method TEXT NOT NULL,
                 payment_status TEXT DEFAULT 'Pending',
                 delivery_status TEXT DEFAULT 'Not Delivered',
                 order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                 dispatched_date TIMESTAMP)''')
    
    # Create order_items table
    c.execute('''CREATE TABLE IF NOT EXISTS order_items
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 order_id INTEGER,
                 product_id INTEGER,
                 quantity INTEGER NOT NULL,
                 price REAL NOT NULL,
                 FOREIGN KEY (order_id) REFERENCES orders (id),
                 FOREIGN KEY (product_id) REFERENCES products (id))''')
    
    # Create users table
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 username TEXT UNIQUE NOT NULL,
                 email TEXT UNIQUE NOT NULL,
                 password_hash TEXT NOT NULL,
                 role TEXT DEFAULT 'user',
                 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Create wishlist table
    c.execute('''CREATE TABLE IF NOT EXISTS wishlist
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 user_id INTEGER NOT NULL,
                 product_id INTEGER NOT NULL,
                 added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                 FOREIGN KEY (user_id) REFERENCES users (id),
                 FOREIGN KEY (product_id) REFERENCES products (id),
                 UNIQUE(user_id, product_id))''')
    
    # Check if we need to add default data
    c.execute("SELECT COUNT(*) FROM categories")
    if c.fetchone()[0] == 0:
        print("🆕 Adding sample data...")
        
        # Insert sample categories
        categories = [
            ('Electronics', 'Gadgets and devices'),
            ('Clothing', 'Fashion apparel'),
            ('Books', 'Various books and literature'),
            ('Home & Kitchen', 'Home appliances and utensils')
        ]
        c.executemany('INSERT INTO categories (name, description) VALUES (?, ?)', categories)
        
        # Insert sample products
        products = [
            ('Smartphone', 'Latest smartphone with great features', 599.99, 50, 1, '/static/images/placeholder.jpg'),
            ('Laptop', 'High performance laptop', 1299.99, 30, 1, '/static/images/placeholder.jpg'),
            ('T-Shirt', 'Cotton t-shirt', 19.99, 100, 2, '/static/images/placeholder.jpg'),
            ('Novel', 'Bestselling fiction book', 12.99, 200, 3, '/static/images/placeholder.jpg'),
            ('Coffee Maker', 'Automatic coffee machine', 89.99, 40, 4, '/static/images/placeholder.jpg')
        ]
        c.executemany('INSERT INTO products (name, description, price, stock, category_id, image_url) VALUES (?, ?, ?, ?, ?, ?)', products)
        
        # Create admin user
        admin_hash = generate_password_hash('admin123')
        c.execute('INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, ?)',
                  ('admin', 'admin@styleshop.com', admin_hash, 'admin'))
        
        # Create regular user
        user_hash = generate_password_hash('user123')
        c.execute('INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)',
                  ('user1', 'user1@example.com', user_hash))
        
        print("✅ Sample data added")
    else:
        print("✅ Database already has data")
    
    conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect('ecommerce.db')
    conn.row_factory = sqlite3.Row
    return conn