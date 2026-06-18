from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import pandas as pd
import json
import time
from datetime import datetime
import requests
from pathlib import Path
import os
import sys
sys.stdout.reconfigure(encoding='utf-8')

class AliExpressImageSearchScraper:
    def __init__(self, headless=True):
        """Initialize the AliExpress image search scraper with Selenium driver"""
        options = webdriver.ChromeOptions()
        if headless:
            options.add_argument('--headless')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        
        # Allow file access for image upload
        prefs = {
            "download.default_directory": str(Path.home() / "Downloads"),
            "download.prompt_for_download": False,
        }
        options.add_experimental_option("prefs", prefs)
        
        self.driver = webdriver.Chrome(options=options)
        self.search_results = []
        self.image_cache_dir = Path("./image_cache")
        self.image_cache_dir.mkdir(exist_ok=True)
        
    def download_image(self, image_url, product_name="product", asin=""):
        """Download image from URL to local cache"""
        try:
            # Create safe filename
            safe_name = "".join(c for c in product_name[:30] if c.isalnum() or c in (' ', '-', '_')).strip()
            filename = f"{safe_name}_{asin}.jpg" if asin else f"{safe_name}.jpg"
            filepath = self.image_cache_dir / filename
            
            # Skip if already downloaded
            if filepath.exists():
                print(f"    Image already cached: {filename}")
                return str(filepath)
            
            # Download image
            print(f"    Downloading image: {filename}")
            response = requests.get(image_url, timeout=10)
            response.raise_for_status()
            
            with open(filepath, 'wb') as f:
                f.write(response.content)
            
            print(f"    ✓ Saved to: {filepath}")
            return str(filepath)
            
        except Exception as e:
            print(f"    Error downloading image: {str(e)}")
            return None
    
    def debug_page(self, filename_prefix="debug"):
        """Save page HTML and screenshot for debugging"""
        try:
            # Save HTML
            html_file = f"{filename_prefix}_page.html"
            with open(html_file, 'w', encoding='utf-8') as f:
                f.write(self.driver.page_source)
            print(f"    Debug: Saved HTML to {html_file}")
            
            # Save screenshot
            screenshot_file = f"{filename_prefix}_screenshot.png"
            self.driver.save_screenshot(screenshot_file)
            print(f"    Debug: Saved screenshot to {screenshot_file}")
            
            # Save current URL
            print(f"    Debug: Current URL: {self.driver.current_url}")
            
        except Exception as e:
            print(f"    Debug: Error saving debug info: {str(e)}")
    
    def search_by_image(self, image_path, max_results=10):
        """
        Search AliExpress using an image
        
        Parameters:
        image_path: local path to the image file
        max_results: maximum number of results to extract
        
        Returns: list of product matches
        """
        try:
            print(f"\n  Searching AliExpress with image: {Path(image_path).name}")
            
            # Navigate to AliExpress image search page
            self.driver.get("https://www.aliexpress.com/")
            time.sleep(3)
            
            # Find and click the image search button
            try:
                # Try multiple selectors for the camera/image search icon
                # Based on the actual AliExpress HTML structure
                image_search_selectors = [
                    # Primary selector - the actual button container
                    "//div[@class='esm--picture-search-btn--2xHyX4O']",
                    "//div[contains(@class, 'picture-search-btn')]",
                    # Parent containers
                    "//div[@class='search--picSearch--3aeyGeH']",
                    "//div[contains(@class, 'picSearch')]",
                    "//div[@class='esm--picture-search-container--1byK0Ue']",
                    "//div[contains(@class, 'picture-search-container')]",
                    # Image element inside button
                    "//img[@alt='Search by image']",
                    # Fallback selectors
                    "//div[contains(@class, 'search-camera')]",
                    "//*[contains(@class, 'search-by-image')]"
                ]
                
                image_button = None
                for selector in image_search_selectors:
                    try:
                        image_button = WebDriverWait(self.driver, 5).until(
                            EC.element_to_be_clickable((By.XPATH, selector))
                        )
                        if image_button:
                            print(f"    ✓ Found image search button using: {selector[:50]}...")
                            break
                    except:
                        continue
                
                if not image_button:
                    print("    Error: Could not find image search button")
                    print("    Trying CSS selector as fallback...")
                    try:
                        # Try CSS selectors
                        css_selectors = [
                            "div.esm--picture-search-btn--2xHyX4O",
                            "div[class*='picture-search-btn']",
                            "div.search--picSearch--3aeyGeH",
                            "img[alt='Search by image']"
                        ]
                        for css_sel in css_selectors:
                            try:
                                image_button = WebDriverWait(self.driver, 3).until(
                                    EC.element_to_be_clickable((By.CSS_SELECTOR, css_sel))
                                )
                                if image_button:
                                    print(f"    ✓ Found with CSS: {css_sel}")
                                    break
                            except:
                                continue
                    except:
                        pass
                
                if not image_button:
                    print("    Error: Could not find image search button with any selector")
                    print("    Saving debug information...")
                    self.debug_page("no_image_button")
                    return []
                
                # Click the button
                try:
                    image_button.click()
                    print("    ✓ Clicked image search button")
                except:
                    # Try JavaScript click if regular click fails
                    print("    Regular click failed, trying JavaScript click...")
                    self.driver.execute_script("arguments[0].click();", image_button)
                    print("    ✓ Clicked with JavaScript")
                
                time.sleep(2)
                
            except Exception as e:
                print(f"    Error clicking image search button: {str(e)}")
                return []
            
            # Upload the image file
            try:
                print("    Looking for file input element...")
                
                # AliExpress typically has a hidden file input
                # Try multiple approaches to find it
                file_input = None
                
                # Method 1: Find by type="file"
                try:
                    file_input = self.driver.find_element(By.CSS_SELECTOR, "input[type='file']")
                    print("    ✓ Found file input (method 1)")
                except:
                    pass
                
                # Method 2: Find by accepting images
                if not file_input:
                    try:
                        file_input = self.driver.find_element(By.CSS_SELECTOR, "input[accept*='image']")
                        print("    ✓ Found file input (method 2)")
                    except:
                        pass
                
                # Method 3: Find any file input and hope it's the right one
                if not file_input:
                    try:
                        file_inputs = self.driver.find_elements(By.TAG_NAME, "input")
                        for inp in file_inputs:
                            if inp.get_attribute("type") == "file":
                                file_input = inp
                                print("    ✓ Found file input (method 3)")
                                break
                    except:
                        pass
                
                if not file_input:
                    print("    Error: Could not find file input element")
                    print("    The page structure may have changed")
                    print("    Saving debug information...")
                    self.debug_page("no_file_input")
                    return []
                
                # Get absolute path
                abs_path = os.path.abspath(image_path)
                print(f"    Uploading: {abs_path}")
                
                # Make sure file exists
                if not os.path.exists(abs_path):
                    print(f"    Error: File not found at {abs_path}")
                    return []
                
                # Send the file path to the input
                file_input.send_keys(abs_path)
                print("    ✓ File path sent to input")
                time.sleep(3)
                
                print("    ✓ Image uploaded, waiting for results...")
                
                # Wait for search results to load - give it more time
                time.sleep(7)  # Increased wait time for image processing
                
            except Exception as e:
                print(f"    Error uploading image: {str(e)}")
                return []
            
            # Extract search results
            results = self.extract_search_results(max_results)
            
            return results
            
        except Exception as e:
            print(f"    Error in image search: {str(e)}")
            return []
    
    def extract_search_results(self, max_results=10):
        """Extract comprehensive product information from AliExpress image search results"""
        
        js_script = """
            function extractAliExpressProducts(maxResults) {
                var products = [];
                
                function isElementVisible(el) {
                    if (!el) return false;
                    var style = window.getComputedStyle(el);
                    return style.display !== 'none' && 
                           style.visibility !== 'hidden' &&
                           el.offsetWidth > 0 && el.offsetHeight > 0;
                }
                
                function cleanText(text) {
                    if (!text) return 'N/A';
                    return text.replace(/\\s+/g, ' ').trim();
                }
                
                function extractPrice(element) {
                    // Extract price from multiple span elements with inline styles
                    var priceSpans = element.querySelectorAll('span[style*="font-size"]');
                    var priceText = '';
                    
                    for (var i = 0; i < priceSpans.length; i++) {
                        var span = priceSpans[i];
                        var style = span.getAttribute('style') || '';
                        
                        if (style.includes('currency-symbol') || style.includes('show-decimal')) {
                            priceText += span.textContent;
                        }
                    }
                    
                    if (priceText) {
                        return cleanText(priceText);
                    }
                    
                    return cleanText(element.textContent);
                }
                
                // Find product cards based on actual AliExpress HTML
                var productSelectors = [
                    'div.j7_kl',
                    'div.j7_j8',
                    'a.search-card-item',
                    'div.card-out-wrapper'
                ];
                
                var productElements = [];
                for (var i = 0; i < productSelectors.length; i++) {
                    var elements = document.querySelectorAll(productSelectors[i]);
                    if (elements.length > 0) {
                        productElements = elements;
                        console.log('Found ' + elements.length + ' products with: ' + productSelectors[i]);
                        break;
                    }
                }
                
                if (productElements.length === 0) {
                    console.log('No products found!');
                    return products;
                }
                
                for (var i = 0; i < Math.min(productElements.length, maxResults); i++) {
                    var product = productElements[i];
                    if (!isElementVisible(product)) continue;
                    
                    var data = {
                        rank: i + 1,
                        title: 'N/A',
                        price: 'N/A',
                        currency: 'N/A',
                        original_price: 'N/A',
                        savings: 'N/A',
                        rating: 'N/A',
                        num_sold: 'N/A',
                        num_orders: 'N/A',
                        image_url: 'N/A',
                        product_url: 'N/A',
                        product_id: 'N/A',
                        badges: [],
                        badges_text: 'N/A',
                        shipping: 'N/A'
                    };
                    
                    // Extract Product URL and ID
                    var linkEl = product.querySelector('a.search-card-item, a[href*="/item/"]');
                    if (!linkEl && product.tagName === 'A') {
                        linkEl = product;
                    }
                    
                    if (linkEl) {
                        var href = linkEl.getAttribute('href') || linkEl.href;
                        if (href) {
                            if (href.startsWith('//')) {
                                data.product_url = 'https:' + href;
                            } else if (href.startsWith('/')) {
                                data.product_url = 'https://www.aliexpress.com' + href;
                            } else {
                                data.product_url = href;
                            }
                            
                            var idMatch = href.match(/\\/item\\/(\\d+)\\.html/);
                            if (idMatch) {
                                data.product_id = idMatch[1];
                            }
                        }
                    }
                    
                    // Extract Title
                    var titleEl = product.querySelector('h3.j7_k5');
                    if (titleEl) {
                        data.title = cleanText(titleEl.textContent);
                    } else {
                        var titleDiv = product.querySelector('div[title]');
                        if (titleDiv) {
                            var titleAttr = titleDiv.getAttribute('title');
                            if (titleAttr && titleAttr.length > 10) {
                                data.title = cleanText(titleAttr);
                            }
                        }
                    }
                    
                    // Extract Image
                    var imgEl = product.querySelector('img.j7_ck, img.product-img');
                    if (imgEl) {
                        data.image_url = imgEl.src || imgEl.getAttribute('data-src') || imgEl.getAttribute('data-lazy-src') || 'N/A';
                    }
                    
                    // Extract Current Price
                    var priceContainer = product.querySelector('div.j7_cl div.j7_la, div.j7_cl, div.j7_la');
                    if (priceContainer) {
                        data.price = extractPrice(priceContainer);
                        
                        var currSpan = priceContainer.querySelector('span[style*="currency-symbol"]');
                        if (currSpan) {
                            var style = currSpan.getAttribute('style') || '';
                            var currMatch = style.match(/currency-symbol:([^;]+)/);
                            if (currMatch) {
                                data.currency = currMatch[1].trim();
                            }
                        }
                    }
                    
                    // Extract Rating and Sold Count
                    var ratingContainer = product.querySelector('div.j7_lg');
                    if (ratingContainer) {
                        var ratingSpan = ratingContainer.querySelector('span.j7_kv');
                        if (ratingSpan) {
                            data.rating = cleanText(ratingSpan.textContent);
                        }
                        
                        var soldSpan = ratingContainer.querySelector('span.j7_ko');
                        if (soldSpan) {
                            data.num_sold = cleanText(soldSpan.textContent);
                            data.num_orders = data.num_sold;
                        }
                    }
                    
                    // Extract Badges and Savings
                    var badgesContainer = product.querySelector('div.j7_lo');
                    if (badgesContainer) {
                        var badgeSpans = badgesContainer.querySelectorAll('span.nm_nj');
                        for (var j = 0; j < badgeSpans.length; j++) {
                            var badgeTitle = badgeSpans[j].getAttribute('title') || '';
                            var badgeText = cleanText(badgeSpans[j].textContent);
                            
                            if (badgeText) {
                                data.badges.push(badgeText);
                            }
                            
                            if (badgeTitle.toLowerCase().includes('save') || badgeText.toLowerCase().includes('save')) {
                                data.savings = badgeText;
                            }
                        }
                    }
                    
                    // Extract Special Tags
                    var specialTag = product.querySelector('div.mw_m0 span.mw_ae, span.mw_ae');
                    if (specialTag) {
                        var tagText = cleanText(specialTag.textContent);
                        if (tagText) {
                            data.badges.push(tagText);
                        }
                    }
                    
                    // Convert badges array to string
                    if (data.badges.length > 0) {
                        data.badges_text = data.badges.join(' | ');
                    } else {
                        data.badges_text = 'N/A';
                    }
                    
                    // Only add if we have meaningful data
                    if (data.title !== 'N/A' || data.product_url !== 'N/A') {
                        products.push(data);
                    }
                }
                
                console.log('Successfully extracted ' + products.length + ' products');
                return products;
            }
            return extractAliExpressProducts(arguments[0]);
        """
        
        try:
            results = self.driver.execute_script(js_script, max_results)
            print(f"    ✓ Extracted {len(results)} products from AliExpress")
            
            if len(results) == 0:
                print("    ⚠ No products extracted - the page may not have loaded properly")
                print("    Saving debug information...")
                self.debug_page("no_products_extracted")
            else:
                # Show sample of first product
                if results[0]:
                    print(f"    Sample: {results[0].get('title', 'N/A')[:50]}... - {results[0].get('price', 'N/A')}")
            
            return results
        except Exception as e:
            print(f"    Error extracting results: {str(e)}")
            self.debug_page("extraction_error")
            return []
    
    def extract_product_details(self, product_url):
        """
        Visit individual product page and extract comprehensive details
        Including: pricing, shipping, seller info, AND COMPLETE SELLER RATINGS WITH ALL DETAILS
        """
        try:
            print(f"      → Visiting product page...")
            self.driver.get(product_url)
            time.sleep(4)
            
            js_script = """
                function extractProductDetails() {
                    var details = {
                        current_price: 'N/A',
                        original_price: 'N/A',
                        discount_percentage: 'N/A',
                        currency: 'N/A',
                        seller_name: 'N/A',
                        seller_type: 'N/A',
                        seller_url: 'N/A',
                        seller_id: 'N/A',
                        seller_store_number: 'N/A',
                        seller_location: 'N/A',
                        seller_open_since: 'N/A',
                        seller_rating_item_described: 'N/A',
                        seller_rating_item_described_comparison: 'N/A',
                        seller_rating_item_described_num_ratings: 'N/A',
                        seller_rating_item_described_percent_vs_others: 'N/A',
                        seller_rating_item_described_full_title: 'N/A',
                        seller_rating_communication: 'N/A',
                        seller_rating_communication_comparison: 'N/A',
                        seller_rating_communication_num_ratings: 'N/A',
                        seller_rating_communication_percent_vs_others: 'N/A',
                        seller_rating_communication_full_title: 'N/A',
                        seller_rating_shipping_speed: 'N/A',
                        seller_rating_shipping_speed_comparison: 'N/A',
                        seller_rating_shipping_speed_num_ratings: 'N/A',
                        seller_rating_shipping_speed_percent_vs_others: 'N/A',
                        seller_rating_shipping_speed_full_title: 'N/A',
                        shipping_cost: 'N/A',
                        shipping_to: 'N/A',
                        delivery_date_start: 'N/A',
                        delivery_date_end: 'N/A',
                        shipping_badges: 'N/A',
                        fast_delivery_guarantees: 'N/A',
                        return_policy: 'N/A',
                        quantity_available: 'N/A',
                        wishlisted_count: 'N/A',
                        service_commitments: 'N/A'
                    };
                    
                    function cleanText(text) {
                        if (!text) return 'N/A';
                        return text.replace(/\\s+/g, ' ').trim();
                    }
                    
                    // PRICING
                    var priceWrap = document.querySelector('.price-default--wrap--uwQneeq, div[class*="price-default"]');
                    if (priceWrap) {
                        var currentEl = priceWrap.querySelector('.price-default--current--F8OlYIo, span[class*="current"]');
                        if (currentEl) {
                            details.current_price = cleanText(currentEl.textContent);
                            var currMatch = details.current_price.match(/^([^\\d]+)/);
                            if (currMatch) details.currency = currMatch[1].trim();
                        }
                        
                        var origEl = priceWrap.querySelector('.price-default--original--CWcHOit bdi, span[class*="original"] bdi');
                        if (origEl) {
                            details.original_price = cleanText(origEl.textContent);
                        }
                        
                        var discEl = priceWrap.querySelector('.price-default--discount--TvyYuVE bdi, span[class*="discount"] bdi');
                        if (discEl) {
                            details.discount_percentage = cleanText(discEl.textContent);
                        }
                    }
                    
                    // SELLER BASIC INFO
                    var sellerWrap = document.querySelector('a.store-detail--wrap--IhR4e1j, a[class*="store-detail--wrap"]');
                    if (sellerWrap) {
                        var href = sellerWrap.getAttribute('href');
                        if (href) {
                            details.seller_url = href.startsWith('//') ? 'https:' + href : href;
                            var storeMatch = href.match(/\\/store\\/(\\d+)/);
                            if (storeMatch) {
                                details.seller_id = storeMatch[1];
                                details.seller_store_number = storeMatch[1];
                            }
                        }
                        
                        var nameEl = sellerWrap.querySelector('.store-detail--storeName--Lk2FVZ4, span[class*="storeName"]');
                        if (nameEl) {
                            details.seller_name = cleanText(nameEl.textContent);
                        }
                        
                        var typeSpans = sellerWrap.querySelectorAll('span');
                        for (var i = 0; i < typeSpans.length; i++) {
                            var txt = typeSpans[i].textContent;
                            if (txt.includes('(') && txt.includes(')')) {
                                details.seller_type = cleanText(txt);
                                break;
                            }
                        }
                    }
                    
                    // SELLER DETAILED INFO - Find tables with text "Store info" or "store no"
                    var allTables = document.querySelectorAll('table');
                    for (var t = 0; t < allTables.length; t++) {
                        var table = allTables[t];
                        var tableText = table.textContent.toLowerCase();
                        
                        // Check if this is the store info table
                        if (tableText.includes('store no') || tableText.includes('location') || tableText.includes('open since')) {
                            var rows = table.querySelectorAll('tr');
                            for (var i = 0; i < rows.length; i++) {
                                var tds = rows[i].querySelectorAll('td');
                                if (tds.length >= 2) {
                                    var label = cleanText(tds[0].textContent).toLowerCase().replace(':', '').trim();
                                    var value = cleanText(tds[1].textContent);
                                    
                                    if (label.includes('name')) {
                                        details.seller_name = value;
                                    } else if (label.includes('store no')) {
                                        details.seller_store_number = value;
                                    } else if (label.includes('location')) {
                                        details.seller_location = value;
                                    } else if (label.includes('open since')) {
                                        details.seller_open_since = value;
                                    }
                                }
                            }
                        }
                        
                        // Check if this is the ratings table
                        if (tableText.includes('item as described') || tableText.includes('communication') || tableText.includes('shipping speed')) {
                            var rows = table.querySelectorAll('tr');
                            
                            for (var i = 0; i < rows.length; i++) {
                                var tds = rows[i].querySelectorAll('td');
                                if (tds.length >= 2) {
                                    var category = cleanText(tds[0].textContent).toLowerCase();
                                    var valueCell = tds[1];
                                    
                                    var ratingNum = 'N/A';
                                    var bTag = valueCell.querySelector('b');
                                    if (bTag) {
                                        ratingNum = cleanText(bTag.textContent);
                                    }
                                    
                                    // Get full text including badge (Above Average, Below Average, etc)
                                    var fullText = cleanText(valueCell.textContent);
                                    var comparison = fullText.replace(ratingNum, '').trim();
                                    
                                    // Extract detailed info from title attribute
                                    // Example: "4.6 out of 5 (77 ratings), 0.66% higher than other sellers"
                                    var titleAttr = valueCell.getAttribute('title') || '';
                                    var numRatings = 'N/A';
                                    var percentComparison = 'N/A';
                                    
                                    if (titleAttr) {
                                        // Extract number of ratings
                                        var ratingsMatch = titleAttr.match(/\\((\\d+)\\s+ratings?\\)/i);
                                        if (ratingsMatch) {
                                            numRatings = ratingsMatch[1];
                                        }
                                        
                                        // Extract percentage comparison
                                        var percentMatch = titleAttr.match(/([\\d.]+)%\\s+(higher|lower)\\s+than\\s+other\\s+sellers/i);
                                        if (percentMatch) {
                                            var sign = percentMatch[2].toLowerCase() === 'higher' ? '+' : '-';
                                            percentComparison = sign + percentMatch[1] + '%';
                                        }
                                    }
                                    
                                    if (category.includes('item') || category.includes('described')) {
                                        details.seller_rating_item_described = ratingNum;
                                        details.seller_rating_item_described_comparison = comparison;
                                        details.seller_rating_item_described_num_ratings = numRatings;
                                        details.seller_rating_item_described_percent_vs_others = percentComparison;
                                        details.seller_rating_item_described_full_title = titleAttr;
                                    } else if (category.includes('communication')) {
                                        details.seller_rating_communication = ratingNum;
                                        details.seller_rating_communication_comparison = comparison;
                                        details.seller_rating_communication_num_ratings = numRatings;
                                        details.seller_rating_communication_percent_vs_others = percentComparison;
                                        details.seller_rating_communication_full_title = titleAttr;
                                    } else if (category.includes('shipping') || category.includes('speed')) {
                                        details.seller_rating_shipping_speed = ratingNum;
                                        details.seller_rating_shipping_speed_comparison = comparison;
                                        details.seller_rating_shipping_speed_num_ratings = numRatings;
                                        details.seller_rating_shipping_speed_percent_vs_others = percentComparison;
                                        details.seller_rating_shipping_speed_full_title = titleAttr;
                                    }
                                }
                            }
                        }
                    }
                    
                    // SHIPPING INFO - Extract ALL badges including "Free shipping", "Free shipping under X", etc.
                    var shipToEl = document.querySelector('.delivery-v2--to--Mtweg7y, span[class*="delivery-v2--to"]');
                    if (shipToEl) {
                        details.shipping_to = cleanText(shipToEl.textContent);
                    }
                    
                    // Find dynamic shipping container by looking for text content
                    var allDivs = document.querySelectorAll('div');
                    var dynamicShip = null;
                    for (var d = 0; d < allDivs.length; d++) {
                        var divClass = allDivs[d].className || '';
                        if (divClass.includes('dynamic-shipping')) {
                            dynamicShip = allDivs[d];
                            break;
                        }
                    }
                    
                    if (dynamicShip) {
                        var shipLines = dynamicShip.querySelectorAll('div');
                        var shippingBadges = [];
                        var deliveryText = '';
                        
                        for (var i = 0; i < shipLines.length; i++) {
                            var lineClass = shipLines[i].className || '';
                            var lineText = cleanText(shipLines[i].textContent);
                            
                            // Skip if empty or too short
                            if (!lineText || lineText.length < 3) continue;
                            
                            // Extract shipping badges (Free shipping, etc) - look for strong tags
                            var strongTags = shipLines[i].querySelectorAll('strong');
                            for (var j = 0; j < strongTags.length; j++) {
                                var badgeText = cleanText(strongTags[j].textContent);
                                if (badgeText && badgeText.length > 0 && badgeText !== 'N/A') {
                                    // Check if it's a shipping badge (Free shipping, etc)
                                    if (badgeText.toLowerCase().includes('free') || 
                                        badgeText.toLowerCase().includes('shipping') ||
                                        badgeText.toLowerCase().includes('delivery')) {
                                        shippingBadges.push(badgeText);
                                    }
                                    
                                    // Check if it's a delivery date
                                    if (badgeText.match(/[A-Za-z]+\\s+\\d+\\s*-\\s*\\d+/)) {
                                        deliveryText = badgeText;
                                    }
                                }
                            }
                            
                            // Look for delivery dates in the line text
                            // Format: "Delivery: Nov 22 - 27" or just "Nov 22 - 27"
                            if (lineText.toLowerCase().includes('delivery')) {
                                // Extract the date part after "Delivery:"
                                var parts = lineText.split(':');
                                if (parts.length >= 2) {
                                    deliveryText = cleanText(parts[parts.length - 1]);
                                }
                            }
                            
                            // Extract cost info
                            if (lineText.toLowerCase().includes('shipping') && lineText.includes(':')) {
                                var parts = lineText.split(':');
                                if (parts.length >= 2) {
                                    var costPart = cleanText(parts[1]);
                                    if (costPart && costPart !== 'N/A' && !costPart.toLowerCase().includes('delivery')) {
                                        details.shipping_cost = costPart;
                                    }
                                }
                            }
                        }
                        
                        // Parse delivery date range
                        if (deliveryText && deliveryText !== 'N/A') {
                            // Try different date formats
                            // Format 1: "Nov 22 - 27" (same month)
                            var sameMonthMatch = deliveryText.match(/([A-Za-z]+)\\s+(\\d+)\\s*-\\s*(\\d+)/);
                            if (sameMonthMatch) {
                                var month = sameMonthMatch[1];
                                var day1 = sameMonthMatch[2];
                                var day2 = sameMonthMatch[3];
                                details.delivery_date_start = month + ' ' + day1;
                                details.delivery_date_end = month + ' ' + day2;
                            } else {
                                // Format 2: "Nov 22 - Dec 3" (different months)
                                var diffMonthMatch = deliveryText.match(/([A-Za-z]+\\s+\\d+)\\s*-\\s*([A-Za-z]+\\s+\\d+)/);
                                if (diffMonthMatch) {
                                    details.delivery_date_start = cleanText(diffMonthMatch[1]);
                                    details.delivery_date_end = cleanText(diffMonthMatch[2]);
                                }
                            }
                        }
                        
                        if (shippingBadges.length > 0) {
                            details.shipping_badges = shippingBadges.join(' | ');
                        }
                    }
                    
                    // Fast delivery guarantees
                    var fastItems = document.querySelectorAll('.shipping--descText--UVpscND, div[class*="shipping--descText"]');
                    var guarantees = [];
                    for (var i = 0; i < fastItems.length; i++) {
                        var txt = cleanText(fastItems[i].textContent);
                        if (txt && txt !== 'N/A') guarantees.push(txt);
                    }
                    if (guarantees.length > 0) {
                        details.fast_delivery_guarantees = guarantees.join(' | ');
                    }
                    
                    // Return policy
                    var shipTitles = document.querySelectorAll('.shipping--title--sZAnuQw, div[class*="shipping--title"]');
                    for (var i = 0; i < shipTitles.length; i++) {
                        var txt = shipTitles[i].textContent;
                        if (txt.toLowerCase().includes('return')) {
                            details.return_policy = cleanText(txt);
                            break;
                        }
                    }
                    
                    // QUANTITY
                    var qtyEl = document.querySelector('.quantity--info--jnoo_pD span, div[class*="quantity--info"] span');
                    if (qtyEl) {
                        details.quantity_available = cleanText(qtyEl.textContent);
                    }
                    
                    // WISHLIST COUNT
                    var wishEl = document.querySelector('.share-and-wish--wishText--RSGNBfP, span[class*="wishText"]');
                    if (wishEl) {
                        details.wishlisted_count = cleanText(wishEl.textContent);
                    }
                    
                    // SERVICE COMMITMENTS
                    var serviceTexts = [];
                    var serviceEls = document.querySelectorAll('.shipping--descText--UVpscND');
                    for (var i = 0; i < serviceEls.length; i++) {
                        var txt = cleanText(serviceEls[i].textContent);
                        if (txt && txt !== 'N/A') serviceTexts.push(txt);
                    }
                    if (serviceTexts.length > 0) {
                        details.service_commitments = serviceTexts.join(' | ');
                    }
                    
                    return details;
                }
                return extractProductDetails();
            """
            
            details = self.driver.execute_script(js_script)
            
            if details:
                print(f"      ✓ Price: {details.get('current_price')} (was {details.get('original_price')})")
                print(f"      ✓ Seller: {details.get('seller_name', 'N/A')[:35]}")
                print(f"      ✓ Location: {details.get('seller_location')} | Open since: {details.get('seller_open_since')}")
                print(f"      ✓ Ratings - Item: {details.get('seller_rating_item_described')}/5 ({details.get('seller_rating_item_described_num_ratings')} ratings, {details.get('seller_rating_item_described_percent_vs_others')})")
                print(f"      ✓ Ratings - Comm: {details.get('seller_rating_communication')}/5 ({details.get('seller_rating_communication_num_ratings')} ratings, {details.get('seller_rating_communication_percent_vs_others')})")
                print(f"      ✓ Ratings - Ship: {details.get('seller_rating_shipping_speed')}/5 ({details.get('seller_rating_shipping_speed_num_ratings')} ratings, {details.get('seller_rating_shipping_speed_percent_vs_others')})")
                print(f"      ✓ Shipping: {details.get('shipping_badges')} | {details.get('delivery_date_start')} - {details.get('delivery_date_end')}")
                return details
            else:
                print(f"      ✗ No details extracted")
                return None
                
        except Exception as e:
            print(f"      ✗ Error: {str(e)}")
            return None
    
    def search_amazon_products_on_aliexpress(self, amazon_products, max_results_per_product=5, extract_full_details=True):
        """
        Take Amazon product data and search each image on AliExpress
        
        Parameters:
        amazon_products: list of dicts or DataFrame with Amazon product data
        max_results_per_product: how many AliExpress matches to get per Amazon product
        extract_full_details: if True, visit each product page to get detailed info (slower but complete)
        
        Returns: list of match results
        """
        
        # Convert DataFrame to list if needed
        if isinstance(amazon_products, pd.DataFrame):
            amazon_products = amazon_products.to_dict('records')
        
        all_matches = []
        
        print(f"\n{'='*60}")
        print(f"Starting AliExpress Image Search for {len(amazon_products)} Amazon Products")
        print(f"{'='*60}\n")
        
        for idx, amazon_product in enumerate(amazon_products):
            print(f"\n[{idx + 1}/{len(amazon_products)}] Processing Amazon Product:")
            
            # Get product info
            product_name = amazon_product.get('name', 'Unknown')
            asin = amazon_product.get('asin', '')
            image_url = amazon_product.get('image_url') or amazon_product.get('primary_image', '')
            
            print(f"  Name: {product_name[:60]}")
            print(f"  ASIN: {asin}")
            print(f"  Image URL: {image_url[:60]}...")
            
            if not image_url or image_url == 'N/A':
                print("  ⚠ No image URL found, skipping...")
                continue
            
            # Download the Amazon image
            image_path = self.download_image(image_url, product_name, asin)
            
            if not image_path:
                print("  ⚠ Failed to download image, skipping...")
                continue
            
            # Search AliExpress with this image
            aliexpress_results = self.search_by_image(image_path, max_results=max_results_per_product)
            
            # Optionally extract full details from each product page
            if extract_full_details and aliexpress_results:
                print(f"  📋 Extracting full details from {len(aliexpress_results)} products...")
                for ali_idx, ali_product in enumerate(aliexpress_results):
                    product_url = ali_product.get('product_url')
                    if product_url and product_url != 'N/A':
                        print(f"    [{ali_idx+1}/{len(aliexpress_results)}] {ali_product.get('title', 'Unknown')[:40]}...")
                        full_details = self.extract_product_details(product_url)
                        if full_details:
                            # Merge full details into the product
                            ali_product.update(full_details)
                        time.sleep(2)  # Be respectful with requests
            
            # Store the match
            match_data = {
                'amazon_product': amazon_product,
                'amazon_asin': asin,
                'amazon_name': product_name,
                'amazon_image_url': image_url,
                'amazon_price': amazon_product.get('price', 'N/A'),
                'amazon_rating': amazon_product.get('rating', 'N/A'),
                'num_aliexpress_matches': len(aliexpress_results),
                'aliexpress_matches': aliexpress_results,
                'searched_at': datetime.now().isoformat()
            }
            
            all_matches.append(match_data)
            
            if aliexpress_results:
                print(f"  ✓ Found {len(aliexpress_results)} matches on AliExpress")
                top_match = aliexpress_results[0]
                print(f"    Top match: {top_match.get('title', 'Unknown')[:50]}...")
                print(f"    Price: {top_match.get('current_price', top_match.get('price', 'N/A'))}")
            else:
                print(f"  ⚠ No matches found on AliExpress")
            
            # Be respectful with requests
            time.sleep(3)
        
        print(f"\n{'='*60}")
        print(f"Search Complete!")
        print(f"{'='*60}")
        print(f"Total Amazon products processed: {len(amazon_products)}")
        print(f"Products with AliExpress matches: {sum(1 for m in all_matches if m['num_aliexpress_matches'] > 0)}")
        
        return all_matches
    
    def save_matches_to_csv(self, matches, filename='aliexpress_matches_complete.csv'):
        """Save match results to CSV with ALL extracted fields including complete seller ratings"""
        flattened = []
        
        for match in matches:
            if match['aliexpress_matches']:
                for ali_product in match['aliexpress_matches']:
                    row = {
                        # AMAZON DATA
                        'amazon_asin': match['amazon_asin'],
                        'amazon_name': match['amazon_name'],
                        'amazon_price': match['amazon_price'],
                        'amazon_rating': match['amazon_rating'],
                        'amazon_image_url': match['amazon_image_url'],
                        
                        # ALIEXPRESS BASIC
                        'aliexpress_rank': ali_product.get('rank', 'N/A'),
                        'aliexpress_product_id': ali_product.get('product_id', 'N/A'),
                        'aliexpress_title': ali_product.get('title', 'N/A'),
                        'aliexpress_url': ali_product.get('product_url', 'N/A'),
                        'aliexpress_image_url': ali_product.get('image_url', 'N/A'),
                        'aliexpress_search_price': ali_product.get('price', 'N/A'),
                        'aliexpress_search_rating': ali_product.get('rating', 'N/A'),
                        'aliexpress_num_sold': ali_product.get('num_sold', 'N/A'),
                        'aliexpress_savings_badge': ali_product.get('savings', 'N/A'),
                        'aliexpress_badges': ali_product.get('badges_text', 'N/A'),
                        
                        # DETAILED PRICING
                        'aliexpress_current_price': ali_product.get('current_price', 'N/A'),
                        'aliexpress_original_price': ali_product.get('original_price', 'N/A'),
                        'aliexpress_discount_percentage': ali_product.get('discount_percentage', 'N/A'),
                        'aliexpress_currency': ali_product.get('currency', 'N/A'),
                        
                        # SELLER INFO
                        'seller_name': ali_product.get('seller_name', 'N/A'),
                        'seller_type': ali_product.get('seller_type', 'N/A'),
                        'seller_store_number': ali_product.get('seller_store_number', 'N/A'),
                        'seller_location': ali_product.get('seller_location', 'N/A'),
                        'seller_open_since': ali_product.get('seller_open_since', 'N/A'),
                        'seller_url': ali_product.get('seller_url', 'N/A'),
                        
                        # SELLER RATINGS - COMPLETE DATA
                        'seller_rating_item_described': ali_product.get('seller_rating_item_described', 'N/A'),
                        'seller_rating_item_described_badge': ali_product.get('seller_rating_item_described_comparison', 'N/A'),
                        'seller_rating_item_described_num_ratings': ali_product.get('seller_rating_item_described_num_ratings', 'N/A'),
                        'seller_rating_item_described_percent_vs_others': ali_product.get('seller_rating_item_described_percent_vs_others', 'N/A'),
                        'seller_rating_item_described_full_text': ali_product.get('seller_rating_item_described_full_title', 'N/A'),
                        
                        'seller_rating_communication': ali_product.get('seller_rating_communication', 'N/A'),
                        'seller_rating_communication_badge': ali_product.get('seller_rating_communication_comparison', 'N/A'),
                        'seller_rating_communication_num_ratings': ali_product.get('seller_rating_communication_num_ratings', 'N/A'),
                        'seller_rating_communication_percent_vs_others': ali_product.get('seller_rating_communication_percent_vs_others', 'N/A'),
                        'seller_rating_communication_full_text': ali_product.get('seller_rating_communication_full_title', 'N/A'),
                        
                        'seller_rating_shipping_speed': ali_product.get('seller_rating_shipping_speed', 'N/A'),
                        'seller_rating_shipping_speed_badge': ali_product.get('seller_rating_shipping_speed_comparison', 'N/A'),
                        'seller_rating_shipping_speed_num_ratings': ali_product.get('seller_rating_shipping_speed_num_ratings', 'N/A'),
                        'seller_rating_shipping_speed_percent_vs_others': ali_product.get('seller_rating_shipping_speed_percent_vs_others', 'N/A'),
                        'seller_rating_shipping_speed_full_text': ali_product.get('seller_rating_shipping_speed_full_title', 'N/A'),
                        
                        # SHIPPING INFO
                        'shipping_badges': ali_product.get('shipping_badges', 'N/A'),
                        'shipping_cost': ali_product.get('shipping_cost', 'N/A'),
                        'shipping_to': ali_product.get('shipping_to', 'N/A'),
                        'delivery_date_start': ali_product.get('delivery_date_start', 'N/A'),
                        'delivery_date_end': ali_product.get('delivery_date_end', 'N/A'),
                        'fast_delivery_guarantees': ali_product.get('fast_delivery_guarantees', 'N/A'),
                        'return_policy': ali_product.get('return_policy', 'N/A'),
                        
                        # STOCK & POPULARITY
                        'quantity_available': ali_product.get('quantity_available', 'N/A'),
                        'wishlisted_count': ali_product.get('wishlisted_count', 'N/A'),
                        
                        # SERVICE
                        'service_commitments': ali_product.get('service_commitments', 'N/A'),
                        
                        # METADATA
                        'searched_at': match['searched_at']
                    }
                    flattened.append(row)
            else:
                # No matches found
                row = {
                    'amazon_asin': match['amazon_asin'],
                    'amazon_name': match['amazon_name'],
                    'amazon_price': match['amazon_price'],
                    'amazon_rating': match['amazon_rating'],
                    'amazon_image_url': match['amazon_image_url'],
                    'aliexpress_rank': 'No matches'
                }
                flattened.append(row)
        
        df = pd.DataFrame(flattened)
        df.to_csv(filename, index=False, encoding='utf-8-sig')
        print(f"\n✓ Complete data with all seller ratings saved to '{filename}'")
        return df
    
    def save_matches_to_json(self, matches, filename='aliexpress_matches_detailed.json'):
        """Save full match data to JSON"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(matches, f, indent=2, ensure_ascii=False)
        print(f"✓ Detailed matches saved to '{filename}'")
    
    def close(self):
        """Close the browser"""
        self.driver.quit()


# # Example usage
# if __name__ == "__main__":
#     print("AliExpress Image Search Scraper")
#     print("="*60)
#     print("\nThis script searches AliExpress using Amazon product images")
#     print("and extracts complete data including full seller ratings.\n")