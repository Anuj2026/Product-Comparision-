from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium import webdriver
import time
import random
import re
from difflib import SequenceMatcher

app = Flask(__name__)
app.secret_key = "your_secret_key"



def get_db_connection():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row  # Enables dictionary-like row access
    return conn


# ========== User Authentication Routes ==========

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        confirm_password = request.form["confirm-password"]

        if password != confirm_password:
            flash("Passwords do not match!", "error")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", (username, hashed_password))
            conn.commit()
            flash("Registration successful! You can now login.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError as e:
            flash(f"Error: {str(e)}", "error")  # Show exact error
            return redirect(url_for("register"))
        finally:
            conn.close()

    return render_template("register.html")



@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username=?", (username,))
        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            flash("Login successful!", "success")
            return redirect(url_for("index"))  # Redirect to index after login
        else:
            flash("Invalid username or password", "error")

    return render_template("login.html")



@app.route("/logout")
def logout():
    session.pop("user_id", None)
    session.pop("username", None)
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))




def get_browser():
    """Initialize Selenium WebDriver."""
    options = webdriver.ChromeOptions()
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
    return webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

def generate_fake_price_history(current_price):
    """Generate 5 fake price points with the last being the current price."""
    try:
        # Remove currency symbols, commas, and whitespace
        current_price = current_price.replace("Rs.", "").replace(",", "").strip()
        current_price = int(float(current_price))  # Convert to integer
    except ValueError:
        print(f"Error parsing price: {current_price}")
        return [0, 0, 0, 0, 0]  # Return a default array if parsing fails

    # Generate fake price history
    fake_prices = [
        current_price + random.randint(-300, -100),
        current_price + random.randint(-500, -200),
        current_price + random.randint(-400, 100),
        current_price + random.randint(-250, 150),
        current_price
    ]
    return fake_prices

def extract_amazon_details(url):
    """Extract product details from Amazon and ensure it's a shoe-related product."""
    driver = get_browser()
    driver.get(url)
    time.sleep(3)
    
    product_info = {"url": url}  # Store URL

    try:
        # Extract category to ensure it's related to shoes
        try:
            breadcrumb = driver.find_element(By.CSS_SELECTOR, "#wayfinding-breadcrumbs_feature_div").text.lower()
        except:
            breadcrumb = ""

        valid_categories = ["shoes", "sneakers", "flip flops", "sliders", "sandals", "footwear"]
        if not any(category in breadcrumb for category in valid_categories):
            print("Product is not a shoe, slider, or flip-flop. Skipping.")
            driver.quit()
            return None  # Reject non-shoe products

        product_info['name'] = driver.find_element(By.ID, "productTitle").text.strip()
        product_info['image'] = driver.find_element(By.ID, "landingImage").get_attribute("src")
        product_info['price'] = driver.find_element(By.CSS_SELECTOR, "span.a-price-whole").text.strip()

        # Extract MRP and Discount
        try:
            product_info['mrp'] = driver.find_element(By.CLASS_NAME, "a-offscreen").text.srip()
        except:
            product_info['mrp'] = "Not Available"
        
        try:
            product_info['discount'] = driver.find_element(By.CSS_SELECTOR, "span.savingsPercentage").text.strip()
        except:
            product_info['discount'] = "No Discount"
        
        try:
            product_info['reviews'] = driver.find_element(By.CSS_SELECTOR, "span.a-size-base").text.strip()
        except:
            product_info['reviews'] = "No Reviews"
        
        try:
            title = driver.find_element(By.ID, "productTitle").text.strip()
        except:
            product_info['brand'] = None
        
        try:
            features_section = driver.find_element(By.ID, "feature-bullets")
            product_info['features'] = [li.text.strip() for li in features_section.find_elements(By.TAG_NAME, "li")]
        except:
            product_info['features'] = []
        
        try:
            color_element = driver.find_element(By.ID, "inline-twister-expanded-dimension-text-color_name")
            product_info['color'] = color_element.text.strip()
        except:
            product_info['color'] = None

        # Fetch Amazon delivery date
        product_info['delivery_date'] = driver.find_element(By.CLASS_NAME, "a-text-bold").text.strip()

        # Generate fake price history
        product_info['price_history'] = generate_fake_price_history(product_info['price'])
        
    except Exception as e:
        print(f"Error extracting details: {e}")
        product_info = None
    finally:
        driver.quit()
    
    return product_info


def extract_amazon_delivery(url):
    """Extract delivery details from Amazon."""
    driver = get_browser()
    driver.get(url)
    time.sleep(3)
    
    try:
        # Look for delivery date (common format: 'Get it by Tuesday, April 23')
        delivery_element = driver.find_element(By.XPATH, "//span[contains(text(), 'Get it by')]")
        delivery_info = delivery_element.text.replace("Get it by ", "").strip()
    except:
        delivery_info = "Not Available"
    finally:
        driver.quit()
    
    return delivery_info

def extract_snapdeal_delivery(url):
    """Extract delivery details from Snapdeal."""
    driver = get_browser()
    driver.get(url)
    time.sleep(3)
    
    try:
        delivery_info = driver.find_element(By.CSS_SELECTOR, "p.expect-delvry").text.strip()
    except:
        delivery_info = "Not Available"
    finally:
        driver.quit()
    
    return delivery_info

def similarity_ratio(str1, str2):
    """Returns a similarity ratio between two strings."""
    return SequenceMatcher(None, str1.lower(), str2.lower()).ratio()

def compute_match_score(name, brand=None, color=None, model=None, features=None, product_name_tokens=None):
    """Scores products based on relevance, prioritizing brand, model, color, and key features."""

    name_lower = name.lower()
    name_tokens = name_lower.split()
    match_score = 0

    # *1. Strong Brand Matching (High Priority)*
    if brand:
        brand_lower = brand.lower()
        if brand_lower in name_lower:
            match_score += 20  # Strong weight for exact brand match
        elif any(similarity_ratio(brand_word, name_lower) > 0.8 for brand_word in brand_lower.split()):
            match_score += 12  

    # *2. Model Name Matching (Higher Priority than Color)*
    if model:
        model_lower = model.lower()
        if model_lower in name_lower:
            match_score += 25  # Strongest priority to exact model name
        elif any(similarity_ratio(model_word, name_lower) > 0.85 for model_word in model_lower.split()):
            match_score += 15  

    # *3. Enhanced Color Matching (Strong, but Secondary to Model Name)*
    if color:
        color_lower = color.lower()
        color_words = color_lower.split()
        
        # Exact color match (e.g., "red" in "iphone red")
        if any(color_word in name_tokens for color_word in color_words):
            match_score += 20
            
        # Partial color match (e.g., "space gray" in "iphone space gray edition")
        elif any(color_word in name_lower for color_word in color_words):
            match_score += 15
            
        # Similar color match (e.g., "spacegrey" vs "space gray")
        elif any(similarity_ratio(color_word, name_word) > 0.8 
                for color_word in color_words 
                for name_word in name_tokens):
            match_score += 10
            
        # Abbreviated color match (e.g., "blk" for "black")
        elif len(color_words) == 1 and len(color_words[0]) > 3:
            # Check for 3-letter abbreviation match
            abbrev = color_words[0][:3]
            if any(name_word.startswith(abbrev) for name_word in name_tokens):
                match_score += 8

    # *4. Product Name Token Matching*
    if product_name_tokens:
        for token in product_name_tokens:
            if token in name_tokens:
                match_score += 6  
            elif any(similarity_ratio(token, name_word) > 0.75 for name_word in name_tokens):
                match_score += 4  

    # *5. Feature Matching*
    if features:
        for feature in features:
            feature_lower = feature.lower()
            if feature_lower in name_lower:
                match_score += 4  
            elif any(similarity_ratio(feature_lower, name_word) > 0.7 for name_word in name_tokens):
                match_score += 2  

    # *6. Penalty for Long Irrelevant Names*
    if len(name_tokens) > (len(product_name_tokens) * 2 if product_name_tokens else 5):  
        match_score -= 10  # Stronger penalty for excessively long names

    return match_score



def find_snapdeal_match(product_name, brand=None, features=None, color=None):
    """Find the best matching product on Snapdeal using improved matching logic."""
    driver = get_browser()
    
    # Extract only the product title (before `|`) and remove unnecessary details
    product_name_cleaned = product_name.split("|")[0].strip()  # Keep only the part before '|'
    product_name_cleaned = re.sub(r"[^a-zA-Z0-9\s]", "", product_name_cleaned)  # Remove special characters
    product_name_cleaned = " ".join(product_name_cleaned.split())  # Clean extra spaces

    # Start with product name
    search_query = product_name_cleaned.replace(" ", "+")

    if brand:
        brand = brand.lower().strip()
        search_query = brand + "+" + search_query  # Brand first

    if color:
        color = color.lower().strip()
        if color not in search_query:
            search_query += f"+{color}"  # Ensure color is always at the end

    print(f"Searching Snapdeal for: {search_query}")  # Debug log
    url = f"https://www.snapdeal.com/search?keyword={search_query}"
    driver.get(url)
    time.sleep(3)

    try:
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div.product-tuple-listing"))
        )

        products = driver.find_elements(By.CSS_SELECTOR, "div.product-tuple-listing")
        best_match = None
        best_score = 0

        brand = brand if brand else ""
        color = color if color else ""
        features = [feature.lower() for feature in features] if features else []
        product_name_tokens = product_name.lower().split()

        for product in products[:5]:  # Limit to first 5 results for better debugging
            try:
                name = product.find_element(By.CSS_SELECTOR, "p.product-title").text.strip()
                price = product.find_element(By.CSS_SELECTOR, "span.product-price").text.strip()
                price = price.replace("Rs.", "").replace(",", "").strip()
                image = product.find_element(By.CSS_SELECTOR, "img.product-image").get_attribute("src")
                product_url = product.find_element(By.TAG_NAME, "a").get_attribute("href")

                # Extract optional details
                mrp = product.find_element(By.CSS_SELECTOR, "span.product-desc-price").text.strip() if \
                    product.find_elements(By.CSS_SELECTOR, "span.product-desc-price") else "Not Available"
                discount = product.find_element(By.CSS_SELECTOR, "span.product-discount").text.strip() if \
                    product.find_elements(By.CSS_SELECTOR, "span.product-discount") else "No Discount"
                reviews = product.find_element(By.CSS_SELECTOR, "span.ratingt").text.strip() if \
                    product.find_elements(By.CSS_SELECTOR, "span.rating") else "No Reviews"

                # Compute match score
                match_score = compute_match_score(name, brand, color, features, product_name_tokens)

                # Debug prints
                print(f"Found product: {name}, Price: Rs. {price}")
                print(f"Match Score for {name}: {match_score}")

                if match_score > best_score:
                    best_match = {
                        "name": name,
                        "price": price,
                        "image": image,
                        "url": product_url,
                        "delivery": extract_snapdeal_delivery(product_url),
                        "mrp": mrp,
                        "discount": discount,
                        "reviews": reviews
                    }
                    best_score = match_score

            except Exception as e:
                print(f"Error processing product: {e}")
                continue

        if best_match:
            # Generate fake price history for Snapdeal
            best_match['price_history'] = generate_fake_price_history(best_match['price'])
            print(f"Best Match: {best_match}")  # Print final best match
            return best_match
        else:
            print("No suitable match found.")
            return None

    except Exception as e:
        print(f"Snapdeal search error: {e}")
        return None

    finally:
        driver.quit()

def store_recent_search(user_id, product_name, image_url, product_url):
    """Stores a recent search in the database, updating existing ones instead of duplicates."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if the product already exists for this user
    cursor.execute("SELECT id FROM recent_searches WHERE user_id = ? AND product_name = ?", (user_id, product_name))
    existing_entry = cursor.fetchone()

    if existing_entry:
        # Update timestamp to bring it to the top
        cursor.execute("""
            UPDATE recent_searches 
            SET timestamp = CURRENT_TIMESTAMP, image_url = ?, product_url = ? 
            WHERE id = ?
        """, (image_url, product_url, existing_entry["id"]))
    else:
        # Insert new search if it doesn't exist
        cursor.execute("""
            INSERT INTO recent_searches (user_id, product_name, image_url, product_url) 
            VALUES (?, ?, ?, ?)
        """, (user_id, product_name, image_url, product_url))

    conn.commit()

    # Keep only the latest 5 searches per user
    cursor.execute("""
        DELETE FROM recent_searches 
        WHERE id NOT IN (
            SELECT id FROM recent_searches WHERE user_id = ? ORDER BY timestamp DESC LIMIT 5
        ) AND user_id = ?
    """, (user_id, user_id))

    conn.commit()
    conn.close()


def get_recent_searches(user_id):
    """Fetches the last 5 searches for the logged-in user, avoiding duplicates."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT product_name, image_url, product_url FROM recent_searches WHERE user_id = ? ORDER BY timestamp DESC LIMIT 5", (user_id,))
    searches = [{"product_name": row["product_name"], "image_url": row["image_url"], "product_url": row["product_url"]} for row in cursor.fetchall()]
    conn.close()
    return searches



@app.route("/", methods=["GET", "POST"])
def index():
    user_logged_in = "user_id" in session
    recent_searches = get_recent_searches(session["user_id"]) if user_logged_in else []

    if request.method == "POST":
        amazon_url = request.form.get("amazon_url")
        if not amazon_url:
            return render_template("index.html", error="Please enter an Amazon URL", user_logged_in=user_logged_in, recent_searches=recent_searches)

        amazon_product = extract_amazon_details(amazon_url)
        if not amazon_product:
            return render_template("index.html", error="Could not extract product details from Amazon", user_logged_in=user_logged_in, recent_searches=recent_searches)

        # Store recent search before comparison
        if user_logged_in:
            store_recent_search(
                session["user_id"], 
                amazon_product['name'], 
                amazon_product['image'],  # Image URL
                amazon_product['url']     # Product URL
            )

        snapdeal_product = find_snapdeal_match(
            product_name=amazon_product['name'],
            brand=amazon_product.get('brand'),
            features=amazon_product.get('features'),
            color=amazon_product.get('color')
        )

        return render_template("index.html", amazon=amazon_product, snapdeal=snapdeal_product, user_logged_in=user_logged_in, recent_searches=recent_searches)

    return render_template("index.html", amazon=None, snapdeal=None, user_logged_in=user_logged_in, recent_searches=recent_searches)


if __name__ == "__main__":
    app.run(debug=True)