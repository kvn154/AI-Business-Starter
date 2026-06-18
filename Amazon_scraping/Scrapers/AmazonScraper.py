from selenium import webdriver
from selenium.common.exceptions import TimeoutException
import pandas as pd
import json
import time
from datetime import datetime
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')

class AmazonScraper:
    def __init__(self, headless=True):
        """Initialize the Amazon scraper with Selenium driver"""
        options = webdriver.ChromeOptions()
        if headless:
            options.add_argument('--headless')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        
        self.driver = webdriver.Chrome(options=options)
        self.all_products = []
        self.all_bestsellers = []
        self.text_with_tags = []
        
    def extract_non_repeated_text_with_tags_verified(self):
        """
        Extracts all text from visible elements without including child element text,
        preserving the order and tag names with minimal visibility verification.
        """
        js_script = """
            function extractNonRepeatedTextWithTagsVerified(element) {
                var elementsWithText = [];
                
                // Helper to check if the element is reasonably visible
                function isElementVisible(el) {
                    var style = window.getComputedStyle(el);
                    return style.display !== 'none' && 
                           style.visibility !== 'hidden' &&
                           el.offsetWidth > 0 && el.offsetHeight > 0;
                }
                
                // Helper to get direct (non-child) text only
                function getDirectText(node) {
                    var directText = '';
                    for (var i = 0; i < node.childNodes.length; i++) {
                        var child = node.childNodes[i];
                        if (child.nodeType === Node.TEXT_NODE) {
                            directText += child.textContent.trim() + ' ';
                        }
                    }
                    return directText.trim();
                }
                
                // Recursively extract text with tag names, applying basic visibility checks
                function traverse(element) {
                    if (!isElementVisible(element)) {
                        return;
                    }
                    
                    // Get direct text content only (excluding child elements' text)
                    var text = getDirectText(element);
                    if (text) {
                        elementsWithText.push({ 
                            text: text, 
                            tag: element.tagName.toLowerCase(),
                            className: element.className,
                            id: element.id
                        });
                    }
                    
                    // Recursively traverse child elements in order
                    for (var i = 0; i < element.children.length; i++) {
                        traverse(element.children[i]);
                    }
                }
                
                traverse(document.body);
                return elementsWithText;
            }
            return extractNonRepeatedTextWithTagsVerified(document.body);
        """
        
        # Execute the JavaScript and retrieve the text with tags
        text_with_tags = self.driver.execute_script(js_script)
        self.text_with_tags = text_with_tags
        return text_with_tags
    def extract_product_data_from_page(self):
        """Extract comprehensive product data from current search results page"""
        js_script = """
                function extractProductData() {
                    var products = [];
                    var productElements = document.querySelectorAll("[data-component-type='s-search-result']");
                    
                    function isElementVisible(el) {
                        if (!el) return false;
                        var style = window.getComputedStyle(el);
                        return style.display !== 'none' && 
                               style.visibility !== 'hidden' &&
                               el.offsetWidth > 0 && el.offsetHeight > 0;
                    }
                    
                    function getDirectText(node) {
                        var directText = '';
                        for (var i = 0; i < node.childNodes.length; i++) {
                            var child = node.childNodes[i];
                            if (child.nodeType === Node.TEXT_NODE) {
                                directText += child.textContent.trim() + ' ';
                            }
                        }
                        return directText.trim();
                    }
                    
                    function cleanText(text) {
                        if (!text) return 'N/A';
                        return text.replace(/[\u2713\u2714\u2715\u2716]/g, 'YES')
                                 .replace(/[\u2717\u2718]/g, 'NO')
                                 .replace(/[\u2022\u25CF\u25E6]/g, '-')
                                 .replace(/[\u2019\u2018]/g, "'")
                                 .replace(/[\u201C\u201D]/g, '"')
                                 .replace(/[\u2013\u2014]/g, '-')
                                 .replace(/[\u2026]/g, '...')
                                 .replace(/\s+/g, ' ')
                                 .trim();
                    }
                    
                    for (var i = 0; i < productElements.length; i++) {
                        var product = productElements[i];
                        if (!isElementVisible(product)) continue;
                        
                        var data = {
                            asin: product.getAttribute('data-asin') || 'N/A',
                            serial_number: i + 1,
                            name: 'N/A',
                            description: 'N/A',
                            image_url: 'N/A',
                            product_url: 'N/A',
                            price: 'N/A',
                            price_decimal: 'N/A',
                            was_price: 'N/A',
                            rating: 'N/A',
                            num_reviews: 'N/A',
                            num_purchases: 'N/A',
                            badge: 'N/A',
                            availability: 'N/A',
                            shipping_info: 'N/A',
                            delivery_normal: 'N/A',
                            delivery_fast: 'N/A',
                            brand: 'N/A',
                            sponsored: 'N/A',
                            all_text_elements: [],
                            all_attributes: {}
                        };
                        
                        // Check if sponsored
                        var sponsoredEl = product.querySelector('[data-component-type="sp-sponsored-result"]') ||
                                          product.querySelector('.puis-sponsored-label-text');
                        data.sponsored = sponsoredEl ? 'Yes' : 'No';
                        
                        // Extract name/title
                        // This selector works for both sponsored (span inside h2) and regular (span inside h2)
                        var titleEl = product.querySelector('h2 span.a-text-normal') ||
                                    product.querySelector('h2.a-size-base-plus span') ||
                                    product.querySelector('h2 a span') ||
                                    product.querySelector('h2 span');
                        
                        if (titleEl && isElementVisible(titleEl)) {
                            data.name = cleanText(titleEl.textContent || titleEl.innerText);
                        } else {
                            var h2El = product.querySelector('h2');
                            if (h2El) {
                                data.name = cleanText(h2El.textContent || h2El.innerText);
                            }
                        }

                        // Extract brand
                        var brandEl = product.querySelector('h5.s-line-clamp-1');
                        if (brandEl && isElementVisible(brandEl)) {
                            data.brand = cleanText(brandEl.textContent);
                        } else {
                            var h2El = product.querySelector('h2');
                            if (h2El && h2El.parentElement && h2El.parentElement.previousElementSibling) {
                                var potentialBrandEl = h2El.parentElement.previousElementSibling;
                                if (potentialBrandEl && potentialBrandEl.tagName.toLowerCase() === 'span' && !potentialBrandEl.querySelector('a')) {
                                    data.brand = cleanText(potentialBrandEl.textContent);
                                }
                            }
                        }
                        
                        // *** MODIFIED LOGIC: Extract product URL (FIXED FOR SPONSORED) ***
                        // This now accounts for both structures: <a> wrapping <h2> (sponsored) and <a> inside <h2> (regular)
                        var urlEl = product.querySelector('a.a-link-normal.s-line-clamp-4') || // Priority 1: Sponsored link wrapping h2 (your snippet)
                                  product.querySelector('h2 a.a-link-normal') ||             // Priority 2: Link inside h2 (regular item)
                                  product.querySelector('a.a-link-normal.s-underline-text') || // Priority 3: Other title links
                                  product.querySelector('a.s-no-outline[href*="/dp/"]') ||     // Priority 4: The image link
                                  product.querySelector('a.a-link-normal[href*="/dp/"]');    // Fallback: Any product link
                        if (urlEl) {
                            data.product_url = urlEl.href;
                        }
                        
                        // Extract image
                        var imgEl = product.querySelector('img.s-image') ||
                                  product.querySelector('img[data-image-latency="s-product-image"]');
                        if (imgEl) {
                            data.image_url = imgEl.src || imgEl.getAttribute('data-src') || imgEl.getAttribute('srcset') || 'N/A';
                        }
                        
                        // Extract price
                        var priceWholeEl = product.querySelector('.a-price-whole');
                        var priceFractionEl = product.querySelector('.a-price-fraction');
                        if (priceWholeEl && isElementVisible(priceWholeEl)) {
                            data.price = cleanText(priceWholeEl.textContent);
                            if (priceFractionEl) {
                                data.price_decimal = cleanText(priceFractionEl.textContent);
                                data.price = data.price + data.price_decimal;
                            }
                        }

                        // Extract "Was" Price
                        var wasPriceEl = product.querySelector('span.a-price.a-text-price[data-a-strike="true"] .a-offscreen');
                        if (wasPriceEl) {
                            data.was_price = cleanText(wasPriceEl.textContent);
                        }
                        
                        // Extract rating
                        var ratingEl = product.querySelector('.a-icon-alt') ||
                                     product.querySelector('i.a-icon-star-small .a-icon-alt');
                        if (ratingEl) {
                            data.rating = cleanText(ratingEl.textContent);
                        }
                        
                        // Extract number of reviews/ratings
                        var reviewsEl = product.querySelector('span[aria-label*="stars"]');
                        if (reviewsEl) {
                            var ariaLabel = reviewsEl.getAttribute('aria-label');
                            data.num_reviews = cleanText(ariaLabel);
                        } else {
                            reviewsEl = product.querySelector('.s-underline-text') ||
                                      product.querySelector('a[href*="#customerReviews"] span');
                            if (reviewsEl && isElementVisible(reviewsEl)) {
                                data.num_reviews = cleanText(reviewsEl.textContent);
                            }
                        }
                        
                        // Extract description/snippet
                        var descEl = product.querySelector('.a-size-base-plus.a-color-base') ||
                                   product.querySelector('.a-size-base.a-color-base');
                        if (descEl && isElementVisible(descEl)) {
                            data.description = cleanText(descEl.textContent);
                        }
                        
                        // Extract badge (Best Seller, Amazon's Choice, etc.)
                        var badgeEl = product.querySelector('.a-badge-label') ||
                                    product.querySelector('.s-badge-label-text') ||
                                    product.querySelector('.puis-label-popover-default span');
                        if (badgeEl && isElementVisible(badgeEl)) {
                            data.badge = cleanText(badgeEl.textContent);
                        }
                        
                        // Extract availability
                        var availEl = product.querySelector('.a-size-base.a-color-price');
                        if (availEl && isElementVisible(availEl)) {
                            data.availability = cleanText(availEl.textContent);
                        }
                        
                        // Extract shipping & delivery info
                        var deliveryBlockEl = product.querySelector('div[data-cy="delivery-block"]');
                        if (deliveryBlockEl && isElementVisible(deliveryBlockEl)) {
                            // Get Normal Delivery
                            var normalDelivEl = deliveryBlockEl.querySelector('.udm-primary-delivery-message .a-text-bold');
                            if (normalDelivEl) {
                                data.delivery_normal = cleanText(normalDelivEl.textContent);
                            }

                            // Get Fast Delivery
                            var fastDelivEl = deliveryBlockEl.querySelector('.udm-secondary-delivery-message .a-text-bold');
                            if (fastDelivEl) {
                                data.delivery_fast = cleanText(fastDelivEl.textContent);
                            }

                            // Get overall shipping info (the whole block's text)
                            data.shipping_info = cleanText(deliveryBlockEl.textContent);

                        } else {
                            // Fallback to old shipping info logic (just in case)
                            var shipEl = product.querySelector('.a-color-base.a-text-bold') ||
                                         product.querySelector('[data-component-type="s-shipping-badge"]');
                            if (shipEl && isElementVisible(shipEl)) {
                                data.shipping_info = cleanText(shipEl.textContent);
                                if (shipEl.textContent.match(/Mon|Tue|Wed|Thu|Fri|Sat|Sun|Today|Tomorrow/)) {
                                    data.delivery_normal = cleanText(shipEl.textContent);
                                }
                            }
                        }
                        
                        // Extract number of purchases
                        var purchaseEl = product.querySelector('.a-size-base.a-color-secondary');
                        if (purchaseEl && isElementVisible(purchaseEl)) {
                            var purchaseText = cleanText(purchaseEl.textContent);
                            if (purchaseText.includes('bought')) {
                                data.num_purchases = purchaseText;
                            }
                        }
                        
                        // Extract all attributes from data-* attributes
                        var attrs = product.attributes;
                        for (var j = 0; j < attrs.length; j++) {
                            if (attrs[j].name.startsWith('data-')) {
                                data.all_attributes[attrs[j].name] = attrs[j].value;
                            }
                        }
                        
                        // Extract all visible text elements
                        function traverseProduct(element) {
                            if (!isElementVisible(element)) return;
                            var text = getDirectText(element);
                            if (text) {
                                data.all_text_elements.push({
                                    text: cleanText(text),
                                    tag: element.tagName.toLowerCase(),
                                    className: element.className
                                });
                            }
                            for (var k = 0; k < element.children.length; k++) {
                                traverseProduct(element.children[k]);
                            }
                        }
                        
                        traverseProduct(product);
                        products.push(data);
                    }
                    
                    return products;
                }
                return extractProductData();
        """
        
        return self.driver.execute_script(js_script)
    def clean_text_python(self, text):
        """Clean text in Python to remove problematic Unicode characters"""
        if not text or text == 'N/A':
            return text
        
        # Replace problematic Unicode characters
        replacements = {
            '\u2713': 'YES',  # ✓
            '\u2714': 'YES',  # ✔
            '\u2715': 'NO',   # ✕
            '\u2716': 'NO',   # ✖
            '\u2717': 'NO',   # ✗
            '\u2718': 'NO',   # ✘
            '\u2022': '-',    # •
            '\u25CF': '-',    # ●
            '\u25E6': '-',    # ◦
            '\u2019': "'",    # '
            '\u2018': "'",    # '
            '\u201C': '"',    # "
            '\u201D': '"',    # "
            '\u2013': '-',    # –
            '\u2014': '-',    # —
            '\u2026': '...',  # …
        }
        
        for unicode_char, replacement in replacements.items():
            text = text.replace(unicode_char, replacement)
        
        return text
    
    def clean_product_data(self, product_data):
        """Recursively clean all text fields in product data"""
        if isinstance(product_data, dict):
            cleaned = {}
            for key, value in product_data.items():
                cleaned[key] = self.clean_product_data(value)
            return cleaned
        elif isinstance(product_data, list):
            return [self.clean_product_data(item) for item in product_data]
        elif isinstance(product_data, str):
            return self.clean_text_python(product_data)
        else:
            return product_data
    
    def extract_barcode_info(self, product_details_dict):
        """
        Extract UPC/EAN/ISBN from product details dictionary
        Looks for common barcode field names
        """
        barcode_info = {
            'upc': 'N/A',
            'ean': 'N/A',
            'isbn': 'N/A',
            'isbn_10': 'N/A',
            'isbn_13': 'N/A'
        }
        
        if not product_details_dict:
            return barcode_info
        
        # Common field names to look for
        barcode_fields = {
            'upc': ['upc', 'upc code', 'universal product code'],
            'ean': ['ean', 'ean code', 'european article number'],
            'isbn': ['isbn', 'isbn-13', 'isbn-10'],
            'isbn_10': ['isbn-10', 'isbn 10'],
            'isbn_13': ['isbn-13', 'isbn 13']
        }
        
        # Search through product details
        for key, value in product_details_dict.items():
            key_lower = key.lower().strip()
            
            for barcode_type, search_terms in barcode_fields.items():
                if any(term in key_lower for term in search_terms):
                    # Clean the value - remove extra spaces and format
                    clean_value = str(value).strip()
                    if clean_value and clean_value != 'N/A':
                        barcode_info[barcode_type] = clean_value
        
        return barcode_info
    
    def extract_bestseller_details(self, product_url):
        """Navigate to a product detail page and extract comprehensive information including UPC/EAN"""
        try:
            # Encode the URL properly and print safely
            safe_url = product_url.encode('ascii', 'ignore').decode('ascii')
            print(f"      Extracting details from: {safe_url}")
        except:
            print(f"      Extracting details from product page...")
        
        try:
            self.driver.get(product_url)
            time.sleep(3)
            
            js_script = """
                function extractProductDetails() {
                    var data = {
                        name: 'N/A',
                        description: 'N/A',
                        full_description: 'N/A',
                        image_urls: [],
                        product_url: window.location.href,
                        price: 'N/A',
                        was_price: 'N/A',
                        rating: 'N/A',
                        num_reviews: 'N/A',
                        num_purchases: 'N/A',
                        delivery_normal: 'N/A',
                        delivery_fast: 'N/A',
                        asin: 'N/A',
                        brand: 'N/A',
                        manufacturer: 'N/A',
                        category: 'N/A',
                        best_sellers_rank: 'N/A',
                        availability: 'N/A',
                        sponsored: 'N/A',
                        upc: 'N/A',
                        ean: 'N/A',
                        isbn: 'N/A',
                        isbn_10: 'N/A',
                        isbn_13: 'N/A',
                        model_number: 'N/A',
                        part_number: 'N/A',
                        features: [],
                        specifications: {},
                        product_details: {}
                    };
                    
                    function isElementVisible(el) {
                        if (!el) return false;
                        var style = window.getComputedStyle(el);
                        return style.display !== 'none' && 
                               style.visibility !== 'hidden' &&
                               el.offsetWidth > 0 && el.offsetHeight > 0;
                    }
                    
                    function cleanText(text) {
                        if (!text) return 'N/A';
                        return text.replace(/[\u2713\u2714\u2715\u2716]/g, 'YES')
                                 .replace(/[\u2717\u2718]/g, 'NO')
                                 .replace(/[\u2022\u25CF\u25E6]/g, '-')
                                 .replace(/[\u2019\u2018]/g, "'")
                                 .replace(/[\u201C\u201D]/g, '"')
                                 .replace(/[\u2013\u2014]/g, '-')
                                 .replace(/[\u2026]/g, '...')
                                 .replace(/\s+/g, ' ')
                                 .trim();
                    }
                    
                    // Extract title/name
                    var titleEl = document.getElementById('productTitle');
                    if (titleEl) data.name = cleanText(titleEl.textContent);
                    
                    // Extract images
                    var mainImg = document.getElementById('landingImage');
                    if (mainImg) {
                        data.image_urls.push(mainImg.src);
                    }
                    var imgThumbs = document.querySelectorAll('.imageThumbnail img, #altImages img');
                    for (var i = 0; i < imgThumbs.length; i++) {
                        var src = imgThumbs[i].src || imgThumbs[i].getAttribute('data-old-hires');
                        if (src && data.image_urls.indexOf(src) === -1) {
                            data.image_urls.push(src);
                        }
                    }
                    
                    // Extract price
                    var priceEl = document.querySelector('.a-price .a-offscreen');
                    if (priceEl) {
                        data.price = cleanText(priceEl.textContent);
                    } else {
                        priceEl = document.querySelector('#priceblock_ourprice, #priceblock_dealprice, .a-price-whole');
                        if (priceEl) data.price = cleanText(priceEl.textContent);
                    }

                    // Extract "Was" Price
                    var wasPriceEl = document.querySelector('span.a-price.a-text-price[data-a-strike="true"] .a-offscreen');
                    if (wasPriceEl) {
                        data.was_price = cleanText(wasPriceEl.textContent);
                    }
                    
                    // Extract rating
                    var ratingEl = document.querySelector('.a-icon-star .a-icon-alt');
                    if (ratingEl) data.rating = cleanText(ratingEl.textContent);
                    
                    // Extract number of reviews
                    var reviewsEl = document.getElementById('acrCustomerReviewText');
                    if (reviewsEl) data.num_reviews = cleanText(reviewsEl.textContent);

                    // Extract number of purchases
                    var purchaseEl = document.querySelector('#social-proofing-faceout-title-tk_social_proofing_anchor span') ||
                                     document.querySelector('.a-size-base.a-color-secondary[data-a-max-rows="1"]');
                    if (purchaseEl && purchaseEl.textContent.includes('bought')) {
                        data.num_purchases = cleanText(purchaseEl.textContent);
                    }
                    
                    // Extract ASIN
                    var asinMatch = window.location.href.match(/\/dp\/([A-Z0-9]{10})/);
                    if (asinMatch) data.asin = asinMatch[1];
                    
                    // Extract brand
                    var brandEl = document.querySelector('#bylineInfo');
                    if (brandEl) {
                         var brandText = cleanText(brandEl.textContent);
                         brandText = brandText.replace('Visit the', '').replace('Store', '').replace('Brand:', '').trim();
                         data.brand = brandText;
                    }
                    
                    // Extract availability
                    var availEl = document.getElementById('availability');
                    if (availEl) data.availability = cleanText(availEl.textContent);

                    // Extract delivery info
                    var normalDelivEl = document.querySelector('#delivery-block-first-line-text .a-text-bold') ||
                                        document.querySelector('div[data-csa-c-id*="delivery-promise"] span.a-text-bold');
                    if (normalDelivEl) {
                        data.delivery_normal = cleanText(normalDelivEl.textContent);
                    }
                    var fastDelivEl = document.querySelector('#fastest-delivery-ingress-link .a-text-bold') ||
                                      document.querySelector('a[href*="fastest-delivery"] .a-text-bold');
                    if (fastDelivEl) {
                        data.delivery_fast = cleanText(fastDelivEl.textContent);
                    }
                    
                    // Extract short description (features)
                    var descEl = document.querySelector('#feature-bullets');
                    if (descEl) data.description = cleanText(descEl.textContent);
                    
                    // Extract full description
                    var fullDescEl = document.querySelector('#productDescription');
                    if (fullDescEl) data.full_description = cleanText(fullDescEl.textContent);
                    
                    // Extract feature bullets
                    var featureEls = document.querySelectorAll('#feature-bullets li');
                    for (var i = 0; i < featureEls.length; i++) {
                        var text = cleanText(featureEls[i].textContent);
                        if (text && text !== 'N/A') data.features.push(text);
                    }
                    
                    // *** ENHANCED: Extract product details and barcodes ***
                    var detailRows = document.querySelectorAll('#productDetails_techSpec_section_1 tr, .prodDetTable tr');
                    for (var i = 0; i < detailRows.length; i++) {
                        var th = detailRows[i].querySelector('th');
                        var td = detailRows[i].querySelector('td');
                        if (th && td) {
                            var key = cleanText(th.textContent);
                            var value = cleanText(td.textContent);
                            data.product_details[key] = value;
                            
                            var keyLower = key.toLowerCase();
                            
                            // Extract specific identifiers
                            if (keyLower.includes('manufacturer')) {
                                data.manufacturer = value;
                            } else if (keyLower.includes('best sellers rank')) {
                                data.best_sellers_rank = value;
                            } else if (keyLower.includes('upc') || keyLower === 'upc') {
                                data.upc = value;
                            } else if (keyLower.includes('ean') || keyLower === 'ean') {
                                data.ean = value;
                            } else if (keyLower.includes('isbn-13') || keyLower === 'isbn-13') {
                                data.isbn_13 = value;
                                data.isbn = value; // Also set generic ISBN
                            } else if (keyLower.includes('isbn-10') || keyLower === 'isbn-10') {
                                data.isbn_10 = value;
                                if (data.isbn === 'N/A') data.isbn = value;
                            } else if (keyLower.includes('isbn') && !keyLower.includes('10') && !keyLower.includes('13')) {
                                data.isbn = value;
                            } else if (keyLower.includes('model number') || keyLower === 'model number') {
                                data.model_number = value;
                            } else if (keyLower.includes('part number') || keyLower === 'part number') {
                                data.part_number = value;
                            }
                        }
                    }
                    
                    // Additional product details from detail bullets
                    var detailBullets = document.querySelectorAll('#detailBullets_feature_div li');
                    for (var i = 0; i < detailBullets.length; i++) {
                        var text = cleanText(detailBullets[i].textContent);
                        if (text.includes(':')) {
                            var parts = text.split(':');
                            var key = parts[0].trim();
                            var value = parts.slice(1).join(':').trim();
                            data.product_details[key] = value;
                            
                            var keyLower = key.toLowerCase();
                            
                            if (keyLower.includes('best sellers rank')) {
                                data.best_sellers_rank = value;
                            } else if (keyLower.includes('manufacturer')) {
                                data.manufacturer = value;
                            } else if (keyLower === 'asin') {
                                data.asin = value;
                            } else if (keyLower.includes('upc') || keyLower === 'upc') {
                                data.upc = value;
                            } else if (keyLower.includes('ean') || keyLower === 'ean') {
                                data.ean = value;
                            } else if (keyLower.includes('isbn-13')) {
                                data.isbn_13 = value;
                                data.isbn = value;
                            } else if (keyLower.includes('isbn-10')) {
                                data.isbn_10 = value;
                                if (data.isbn === 'N/A') data.isbn = value;
                            } else if (keyLower.includes('isbn')) {
                                data.isbn = value;
                            } else if (keyLower.includes('model number')) {
                                data.model_number = value;
                            } else if (keyLower.includes('part number')) {
                                data.part_number = value;
                            }
                        }
                    }
                    
                    // Extract category from breadcrumbs
                    var breadcrumbs = document.querySelectorAll('#wayfinding-breadcrumbs_feature_div a');
                    var categories = [];
                    for (var i = 0; i < breadcrumbs.length; i++) {
                        categories.push(cleanText(breadcrumbs[i].textContent));
                    }
                    if (categories.length > 0) {
                        data.category = categories.join(' > ');
                    }
                    
                    return data;
                }
                return extractProductDetails();
            """
            
            product_data = self.driver.execute_script(js_script)
            
            # Clean the product data to remove problematic Unicode characters
            if product_data:
                product_data = self.clean_product_data(product_data)
                
                # Additional Python-side barcode extraction from product_details
                barcode_info = self.extract_barcode_info(product_data.get('product_details', {}))
                
                # Update with any barcodes found if they weren't already set
                for key in ['upc', 'ean', 'isbn', 'isbn_10', 'isbn_13']:
                    if product_data.get(key) == 'N/A' and barcode_info[key] != 'N/A':
                        product_data[key] = barcode_info[key]
            
            return product_data
            
        except Exception as e:
            error_msg = str(e).encode('ascii', 'ignore').decode('ascii')
            print(f"      Error extracting product details: {error_msg}")
            return None 
    
    def extract_bestsellers_from_page(self):
        """Extract all bestseller products from current bestsellers page at once"""
        js_script = """
            function extractBestsellers() {
                var bestsellers = [];
                
                function isElementVisible(el) {
                    if (!el) return false;
                    var style = window.getComputedStyle(el);
                    return style.display !== 'none' && 
                           style.visibility !== 'hidden' &&
                           el.offsetWidth > 0 && el.offsetHeight > 0;
                }
                
                function cleanText(text) {
                    if (!text) return 'N/A';
                    return text.replace(/[\u2713\u2714\u2715\u2716]/g, 'YES')
                               .replace(/[\u2717\u2718]/g, 'NO')
                               .replace(/[\u2022\u25CF\u25E6]/g, '-')
                               .replace(/[\u2019\u2018]/g, "'")
                               .replace(/[\u201C\u201D]/g, '"')
                               .replace(/[\u2013\u2014]/g, '-')
                               .replace(/[\u2026]/g, '...')
                               .replace(/\s+/g, ' ')
                               .trim();
                }
                
                // Try multiple selectors for bestseller items
                var productElements = document.querySelectorAll('.zg-grid-general-faceout, .a-carousel-card, [data-asin][data-index]');
                
                for (var i = 0; i < productElements.length; i++) {
                    var product = productElements[i];
                    if (!isElementVisible(product)) continue;
                    
                    var data = {
                        rank: i + 1,
                        asin: 'N/A',
                        name: 'N/A',
                        image_url: 'N/A',
                        product_url: 'N/A',
                        price: 'N/A',
                        rating: 'N/A',
                        num_reviews: 'N/A',
                        badge: 'N/A'
                    };
                    
                    // Extract ASIN
                    data.asin = product.getAttribute('data-asin') || 
                               product.getAttribute('data-p13n-asin-metadata') || 
                               'N/A';
                    
                    // Extract rank from badge
                    var rankEl = product.querySelector('.zg-bdg-text, .zg-badge-text');
                    if (rankEl) {
                        var rankText = cleanText(rankEl.textContent);
                        var rankMatch = rankText.match(/(\d+)/);
                        if (rankMatch) {
                            data.rank = parseInt(rankMatch[1]);
                        }
                    }
                    
                    // Extract product name/title
                    var titleEl = product.querySelector('a.a-link-normal div.a-section span.a-size-small, ' +
                                                       'a.a-link-normal span.a-size-small, ' +
                                                       'a.a-link-normal div.p13n-sc-truncate, ' +
                                                       'a.a-link-normal div._cDEzb_p13n-sc-css-line-clamp-3_g3dy1, ' +
                                                       'div.a-section div.a-row a div');
                    if (titleEl && isElementVisible(titleEl)) {
                        data.name = cleanText(titleEl.textContent || titleEl.innerText);
                    }
                    
                    // Extract product URL
                    var urlEl = product.querySelector('a.a-link-normal[href*="/dp/"]');
                    if (urlEl) {
                        data.product_url = urlEl.href;
                    }
                    
                    // Extract image
                    var imgEl = product.querySelector('img');
                    if (imgEl) {
                        data.image_url = imgEl.src || imgEl.getAttribute('data-src') || 'N/A';
                    }
                    
                    // Extract price
                    var priceEl = product.querySelector('.a-price .a-offscreen, ' +
                                                       'span.p13n-sc-price, ' +
                                                       '.a-price-whole');
                    if (priceEl && isElementVisible(priceEl)) {
                        data.price = cleanText(priceEl.textContent);
                    }
                    
                    // Extract rating
                    var ratingEl = product.querySelector('.a-icon-alt, a[title*="out of"]');
                    if (ratingEl) {
                        data.rating = cleanText(ratingEl.getAttribute('title') || ratingEl.textContent);
                    }
                    
                    // Extract number of reviews
                    var reviewsEl = product.querySelector('a[href*="#customerReviews"] span.a-size-small, ' +
                                                         'span.a-size-small[aria-label]');
                    if (reviewsEl && isElementVisible(reviewsEl)) {
                        data.num_reviews = cleanText(reviewsEl.textContent || reviewsEl.getAttribute('aria-label'));
                    }
                    
                    // Extract badge (if any)
                    var badgeEl = product.querySelector('.a-badge-label');
                    if (badgeEl && isElementVisible(badgeEl)) {
                        data.badge = cleanText(badgeEl.textContent);
                    }
                    
                    // Only add if we have at least a name or ASIN
                    if (data.name !== 'N/A' || data.asin !== 'N/A') {
                        bestsellers.push(data);
                    }
                }
                
                return bestsellers;
            }
            return extractBestsellers();
        """
        
        return self.driver.execute_script(js_script)
    
    def scrape_bestsellers_page(self, bestseller_url, category_name):
        """Scrape all bestsellers from a best sellers page at once"""
        try:
            safe_category = self.clean_text_python(category_name)
            print(f"Scraping bestsellers from: {safe_category}")
        except:
            print(f"Scraping bestsellers from category...")
        
        try:
            self.driver.get(bestseller_url)
            time.sleep(3)
            
            # Extract all bestseller products from the page at once
            bestsellers = self.extract_bestsellers_from_page()
            
            if not bestsellers or len(bestsellers) == 0:
                print(f"  No bestsellers found on page")
                return 0
            
            # Clean and add metadata to each bestseller
            for product in bestsellers:
                # Clean all text fields
                product = self.clean_product_data(product)
                
                product['category'] = self.clean_text_python(category_name)
                product['bestseller_url'] = bestseller_url
                product['scraped_at'] = datetime.now().isoformat()
                self.all_bestsellers.append(product)
            
            # Safe print of results
            try:
                print(f"  Success: Extracted {len(bestsellers)} bestseller products")
                if len(bestsellers) > 0:
                    first_product = self.clean_text_python(bestsellers[0].get('name', 'Unknown'))[:50]
                    print(f"  Top product: {first_product}...")
            except:
                print(f"  Success: Extracted {len(bestsellers)} products")
            
            return len(bestsellers)
            
        except Exception as e:
            try:
                safe_category = self.clean_text_python(category_name)
                error_msg = str(e).encode('ascii', 'ignore').decode('ascii')
                print(f"  Error scraping {safe_category}: {error_msg}")
            except:
                print(f"  Error scraping category")
            return 0
    
    def scrape_all_bestseller_categories(self, base_categories=None):
        """
        Scrape all bestsellers from multiple Amazon categories at once
        Similar to keyword scraping - extracts entire page of bestsellers
        """
        if base_categories is None:
            # Default major categories
            base_categories = {
                'Books': 'https://www.amazon.ca/Best-Sellers-Books/zgbs/books',
                'Electronics': 'https://www.amazon.ca/Best-Sellers-Electronics/zgbs/electronics',
                'Computers': 'https://www.amazon.ca/Best-Sellers-Computers-Accessories/zgbs/pc',
                'Home & Kitchen': 'https://www.amazon.ca/Best-Sellers-Home-Kitchen/zgbs/home-garden',
                'Clothing': 'https://www.amazon.ca/Best-Sellers-Clothing-Shoes-Jewelry/zgbs/fashion',
                'Sports': 'https://www.amazon.ca/Best-Sellers-Sports-Outdoors/zgbs/sporting-goods',
                'Toys': 'https://www.amazon.ca/Best-Sellers-Toys-Games/zgbs/toys-and-games',
                'Beauty': 'https://www.amazon.ca/Best-Sellers-Beauty-Personal-Care/zgbs/beauty',
                'Health': 'https://www.amazon.ca/Best-Sellers-Health-Personal-Care/zgbs/hpc',
                'Automotive': 'https://www.amazon.ca/Best-Sellers-Automotive/zgbs/automotive',
            }
        
        total_products = 0
        
        for category_name, url in base_categories.items():
            num_scraped = self.scrape_bestsellers_page(url, category_name)
            total_products += num_scraped
            time.sleep(2)  # Be respectful with requests
        
        print(f"\nTotal bestseller products scraped: {total_products} from {len(base_categories)} categories")
        return self.all_bestsellers
    
    def search_keyword(self, keyword):
        """Search for a keyword on Amazon using JavaScript"""
        print(f"Searching for: {keyword}")
        
        self.driver.get("https://www.amazon.ca")
        time.sleep(3)
        
        try:
            # Use JavaScript to find search box, enter keyword and submit
            js_script = """
                function searchAmazon(keyword) {
                    // Multiple selectors to find the search box
                    var searchBox = document.getElementById('twotabsearchtextbox') ||
                                  document.querySelector('input[name="field-keywords"]') ||
                                  document.querySelector('#nav-search-bar-form input[type="text"]') ||
                                  document.querySelector('input.nav-input');
                    
                    if (!searchBox) {
                        return {success: false, error: 'Search box not found'};
                    }
                    
                    // Clear and set the value
                    searchBox.value = '';
                    searchBox.value = keyword;
                    
                    // Trigger input event to ensure Amazon recognizes the input
                    var inputEvent = new Event('input', { bubbles: true });
                    searchBox.dispatchEvent(inputEvent);
                    
                    var changeEvent = new Event('change', { bubbles: true });
                    searchBox.dispatchEvent(changeEvent);
                    
                    // Find and click the submit button with multiple selectors
                    var submitButton = document.getElementById('nav-search-submit-button') ||
                                     document.querySelector('input[type="submit"].nav-input') ||
                                     document.querySelector('#nav-search-bar-form input[type="submit"]');
                    
                    if (submitButton) {
                        submitButton.click();
                        return {success: true};
                    }
                    
                    // Alternative: submit the form directly
                    var form = searchBox.closest('form');
                    if (form) {
                        form.submit();
                        return {success: true};
                    }
                    
                    return {success: false, error: 'Submit button not found'};
                }
                return searchAmazon(arguments[0]);
            """
            
            result = self.driver.execute_script(js_script, keyword)
            
            if result and result.get('success'):
                time.sleep(4)
                return True
            else:
                error_msg = result.get('error', 'Unknown error') if result else 'Script returned null'
                print(f"Error: {error_msg}")
                return False
                
        except Exception as e:
            print(f"Error searching for '{keyword}': {str(e)}")
            return False
    
    def scrape_page(self, keyword, page_num):
        """Scrape current page and extract product data"""
        print(f"  Scraping page {page_num} for '{keyword}'")
        
        try:
            # Wait for results to load using JavaScript
            js_wait_script = """
                var callback = arguments[arguments.length - 1];
                
                function waitForResults(maxAttempts) {
                    var attempts = 0;
                    var checkInterval = setInterval(function() {
                        attempts++;
                        var results = document.querySelectorAll("[data-component-type='s-search-result']");
                        if (results.length > 0) {
                            clearInterval(checkInterval);
                            callback(true);
                        } else if (attempts >= maxAttempts) {
                            clearInterval(checkInterval);
                            callback(false);
                        }
                    }, 500);
                }
                
                waitForResults(20);
            """
            
            # Wait for results (with timeout handled by JavaScript)
            result = self.driver.execute_async_script(js_wait_script)
            
            if not result:
                print(f"  No results found on page {page_num}")
                return False
            
            # Extract product data using JavaScript
            products = self.extract_product_data_from_page()
            
            # Clean and add metadata to each product
            for product in products:
                # Clean all text fields
                product = self.clean_product_data(product)
                
                product['keyword'] = keyword
                product['page'] = page_num
                product['scraped_at'] = datetime.now().isoformat()
                self.all_products.append(product)
            
            print(f"    Extracted {len(products)} products")
            return len(products) > 0
            
        except Exception as e:
            error_msg = str(e).encode('ascii', 'ignore').decode('ascii')
            print(f"  Error on page {page_num}: {error_msg}")
            return False
    
    def go_to_next_page(self):
        """Navigate to next page if available using JavaScript"""
        try:
            js_script = """
                function goToNextPage() {
                    var nextButton = document.querySelector('.s-pagination-next');
                    if (!nextButton) {
                        return {success: false, error: 'Next button not found'};
                    }
                    
                    // Check if button is disabled
                    if (nextButton.classList.contains('s-pagination-disabled')) {
                        return {success: false, error: 'Next button is disabled'};
                    }
                    
                    // Click the button
                    nextButton.click();
                    return {success: true};
                }
                return goToNextPage();
            """
            
            result = self.driver.execute_script(js_script)
            
            if (result.get('success')):
                time.sleep(3)
                return True
            return False
            
        except Exception as e:
            print(f"  Error navigating to next page: {str(e)}")
            return False
    
    def scrape_keywords(self, keywords_list, max_pages=5):
        """
        Scrape Amazon products based on a list of keywords
        
        Parameters:
        keywords_list: list of search keywords
        max_pages: maximum number of pages to scrape per keyword
        """
        
        for keyword in keywords_list:
            if not self.search_keyword(keyword):
                continue
            
            # Scrape multiple pages
            for page in range(1, max_pages + 1):
                if not self.scrape_page(keyword, page):
                    break
                
                # Try to go to next page
                if page < max_pages:
                    if not self.go_to_next_page():
                        print(f"  No more pages available for '{keyword}'")
                        break
        
        return self.all_products
    
    def extract_full_page_architecture(self):
        """Extract full page architecture with text and tags"""
        print("Extracting full page architecture...")
        self.text_with_tags = self.extract_non_repeated_text_with_tags_verified()
        return self.text_with_tags
    
    def save_page_architecture_to_json(self, filename='page_architecture.json'):
        """Save the page architecture to JSON file"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.text_with_tags, f, indent=2, ensure_ascii=False)
        print(f"Page architecture saved to '{filename}'")
    
    def save_products_to_csv(self, filename='amazon_products.csv'):
        """Save scraped products to CSV"""
        # Create a flattened version for CSV (without nested all_text_elements)
        flattened_products = []
        for product in self.all_products:
            flat_product = {k: v for k, v in product.items() 
                          if k not in ['all_text_elements', 'all_attributes']}
            flat_product['num_text_elements'] = len(product.get('all_text_elements', []))
            flat_product['num_attributes'] = len(product.get('all_attributes', {}))
            flattened_products.append(flat_product)
        
        df = pd.DataFrame(flattened_products)
        df.to_csv(filename, index=False, encoding='utf-8-sig')
        print(f"Products saved to '{filename}'")
        return df
    
    def save_products_to_json(self, filename='amazon_products_detailed.json'):
        """Save full product data including all text elements to JSON"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.all_products, f, indent=2, ensure_ascii=False)
        print(f"Detailed products saved to '{filename}'")
    
    def save_bestsellers_to_csv(self, filename='amazon_bestsellers.csv'):
        """Save scraped bestsellers to CSV"""
        flattened_bestsellers = []
        for product in self.all_bestsellers:
            flat_product = {k: v for k, v in product.items() 
                          if k not in ['features', 'specifications', 'product_details', 'image_urls', 'all_attributes']}
            
            # Add extra fields if they exist (from detailed scraping)
            if 'features' in product:
                flat_product['num_features'] = len(product.get('features', []))
            if 'image_urls' in product:
                flat_product['num_images'] = len(product.get('image_urls', []))
                flat_product['primary_image'] = product.get('image_urls', ['N/A'])[0] if product.get('image_urls') else 'N/A'
            
            flattened_bestsellers.append(flat_product)
        
        df = pd.DataFrame(flattened_bestsellers)
        df.to_csv(filename, index=False, encoding='utf-8-sig')
        print(f"Bestsellers saved to '{filename}'")
        return df
    
    def save_bestsellers_to_json(self, filename='amazon_bestsellers_detailed.json'):
        """Save full bestseller data to JSON"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.all_bestsellers, f, indent=2, ensure_ascii=False)
        print(f"Detailed bestsellers saved to '{filename}'")
    
    def close(self):
        """Close the browser"""
        self.driver.quit()