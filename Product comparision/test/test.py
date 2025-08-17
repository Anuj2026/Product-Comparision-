from flask import Flask, request, render_template
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium import webdriver
import time

app = Flask(__name__)

def get_browser():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
    return webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

def extract_amazon_details(url):
    """Extract product details from Amazon."""
    driver = get_browser()
    driver.get(url)
    time.sleep(3)
    
    product_info = {}
    try:
        product_info['name'] = driver.find_element(By.ID, "productTitle").text.strip()
        product_info['image'] = driver.find_element(By.ID, "landingImage").get_attribute("src")
        product_info['price'] = driver.find_element(By.CSS_SELECTOR, "span.a-price-whole").text.strip()
        
        try:
            product_info['brand'] = driver.find_element(By.ID, "bylineInfo").text.strip()
        except:
            product_info['brand'] = None
        
        try:
            color_element = driver.find_element(By.CSS_SELECTOR, "span.selection")
            product_info['color'] = color_element.text.strip()
        except:
            product_info['color'] = None
    except Exception as e:
        print(f"Error extracting details: {e}")
        product_info = None
    finally:
        driver.quit()
    return product_info

def find_flipkart_match(product_name, brand=None, color=None):
    """Find the best matching product on Flipkart."""
    driver = get_browser()
    search_query = "+".join(product_name.split()[:6])  # Limit query to avoid unnecessary words
    if brand:
        search_query += f"+{brand}"
    if color:
        search_query += f"+{color}"

    print(f"Searching Flipkart for: {search_query}")
    url = f"https://www.flipkart.com/search?q={search_query}"
    driver.get(url)

    try:
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div._1AtVbE"))
        )
        
        products = driver.find_elements(By.CSS_SELECTOR, "div._1AtVbE")
        print(f"Found {len(products)} products on Flipkart.")

        if not products:
            return None

        best_match = None
        best_score = 0

        for product in products[:5]:  # Check top 5 results
            try:
                product_title_element = product.find_element(By.CSS_SELECTOR, "h1._6EBuvT")
                brand = product_title_element.find_element(By.CSS_SELECTOR, "span.mEh187").text.strip()
                product_name = product_title_element.find_element(By.CSS_SELECTOR, "span.VU-ZEZ").text.strip()
                full_product_name = f"{brand} {product_name}"
                price = product.find_element(By.CSS_SELECTOR, "div._30jeq3").text.strip()
                image = product.find_element(By.CSS_SELECTOR, "img._396cs4").get_attribute("src")
                product_url = product.find_element(By.CSS_SELECTOR, "a").get_attribute("href")

                print(f"Found product: {full_product_name}, Price: {price}")

                match_score = sum(1 for word in product_name.lower().split() if word in full_product_name.lower())

                if match_score > best_score:
                    best_match = {
                        "name": full_product_name,
                        "price": price,
                        "image": image,
                        "url": "https://www.flipkart.com" + product_url,
                        "delivery": "Check on Flipkart"
                    }
                    best_score = match_score

            except Exception as e:
                print(f"Error processing Flipkart product: {e}")
                continue

        return best_match if best_score > 2 else None
    except Exception as e:
        print(f"Flipkart search error: {e}")
        return None
    finally:
        driver.quit()

@app.route("/", methods=["GET", "POST"])
def index():
    amazon_product = None
    flipkart_product = None
    error = None
    
    if request.method == "POST":
        amazon_url = request.form.get("amazon_url")
        if amazon_url:
            try:
                amazon_product = extract_amazon_details(amazon_url)
                
                if amazon_product:
                    flipkart_product = find_flipkart_match(
                        product_name=amazon_product["name"],
                        brand=amazon_product["brand"],
                        color=amazon_product["color"]
                    )
            except Exception as e:
                error = str(e)
    
    return render_template("test.html", amazon=amazon_product, flipkart=flipkart_product, error=error)

if __name__ == "__main__":
    app.run(debug=True)
