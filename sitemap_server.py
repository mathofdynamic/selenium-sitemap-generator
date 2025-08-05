import os
import json
import time
import threading
import schedule
from datetime import datetime
from pathlib import Path
from flask import Flask, jsonify, request, send_file
from werkzeug.exceptions import Unauthorized
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, urlunparse
import xml.etree.ElementTree as ET
import logging
from typing import Set, List, Dict
from dataclasses import dataclass
from functools import wraps
import signal
import sys

# Selenium imports with fallback
try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import TimeoutException, WebDriverException
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False
    print("⚠️  Selenium not available. Install with: pip install selenium")

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('sitemap_server.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

@dataclass
class CrawlConfig:
    """Configuration for the website crawler"""
    max_depth: int = 3
    max_pages: int = 500
    delay: float = 2.0
    timeout: int = 20
    use_selenium: bool = True
    headless: bool = True
    respect_robots: bool = True
    user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

class EnhancedSitemapGenerator:
    """
    Enhanced sitemap generator with Selenium support for CSR websites
    """
    
    def __init__(self, config: CrawlConfig = None):
        self.config = config or CrawlConfig()
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': self.config.user_agent})
        self.driver = None
        self.discovered_urls = set()
        self.visited_urls = set()
        
    def _setup_selenium(self):
        """Setup Selenium WebDriver"""
        if not self.config.use_selenium or not SELENIUM_AVAILABLE:
            logger.warning("Selenium not available or disabled. CSR sites may not work properly.")
            return False
            
        try:
            chrome_options = Options()
            if self.config.headless:
                chrome_options.add_argument('--headless')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument('--window-size=1920,1080')
            chrome_options.add_argument(f'--user-agent={self.config.user_agent}')
            chrome_options.add_argument('--disable-blink-features=AutomationControlled')
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            
            # Try to initialize Chrome WebDriver
            try:
                self.driver = webdriver.Chrome(options=chrome_options)
            except Exception as e:
                logger.warning(f"Chrome WebDriver failed: {e}")
                # Try with system Chrome path
                chrome_options.binary_location = self._find_chrome_binary()
                if chrome_options.binary_location:
                    self.driver = webdriver.Chrome(options=chrome_options)
                else:
                    raise Exception("Chrome browser not found")
            
            self.driver.set_page_load_timeout(self.config.timeout)
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            logger.info("✅ Selenium WebDriver initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize Selenium: {e}")
            logger.info("💡 Install Chrome and ChromeDriver, or set use_selenium=False")
            self.config.use_selenium = False
            return False
    
    def _find_chrome_binary(self):
        """Find Chrome binary location"""
        common_paths = [
            "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
            "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
            "/usr/bin/google-chrome",
            "/usr/bin/chromium-browser",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        ]
        
        for path in common_paths:
            if os.path.exists(path):
                return path
        return None
    
    def _cleanup_selenium(self):
        """Clean up Selenium resources"""
        if self.driver:
            try:
                self.driver.quit()
                logger.info("Selenium WebDriver cleaned up")
            except:
                pass
    
    def _normalize_url(self, url: str) -> str:
        """Normalize URL"""
        try:
            parsed = urlparse(url)
            query_parts = []
            if parsed.query:
                params = parsed.query.split('&')
                for param in params:
                    if not any(track in param.lower() for track in ['utm_', 'fbclid', 'gclid', '_ga', 'ref=']):
                        query_parts.append(param)
            
            normalized = urlunparse((
                parsed.scheme,
                parsed.netloc.lower(),
                parsed.path.rstrip('/') or '/',
                parsed.params,
                '&'.join(query_parts),
                ''
            ))
            return normalized
        except:
            return url
    
    def _is_valid_url(self, url: str, base_domain: str) -> bool:
        """Check if URL is valid for crawling"""
        try:
            parsed = urlparse(url)
            base_parsed = urlparse(base_domain)
            
            if parsed.scheme not in ['http', 'https']:
                return False
            
            if parsed.netloc.lower() != base_parsed.netloc.lower():
                return False
            
            skip_extensions = {'.pdf', '.jpg', '.jpeg', '.png', '.gif', '.css', '.js', 
                             '.ico', '.xml', '.txt', '.zip', '.rar', '.exe', '.doc', 
                             '.docx', '.mp4', '.mp3', '.avi', '.mov', '.svg', '.woff', '.ttf'}
            if any(parsed.path.lower().endswith(ext) for ext in skip_extensions):
                return False
            
            skip_paths = {'/admin', '/wp-admin', '/login', '/api/', '/assets/', '/static/', 
                         '/cdn/', '/_next/', '/node_modules/', '/vendor/'}
            if any(skip_path in parsed.path.lower() for skip_path in skip_paths):
                return False
                
            return True
        except:
            return False
    
    def _extract_links_selenium(self, url: str) -> Set[str]:
        """Extract links using Selenium for JavaScript-heavy sites"""
        links = set()
        if not self.driver:
            return links
            
        try:
            logger.info(f"🔍 Loading page with Selenium: {url}")
            self.driver.get(url)
            
            # Wait for page to load
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Additional wait for dynamic content
            time.sleep(3)
            
            # Scroll to load more content (for lazy loading)
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(2)
            
            # Extract all links
            link_elements = self.driver.find_elements(By.TAG_NAME, "a")
            logger.info(f"Found {len(link_elements)} anchor elements")
            
            for element in link_elements:
                try:
                    href = element.get_attribute('href')
                    if href and href.startswith('http'):
                        normalized = self._normalize_url(href)
                        if self._is_valid_url(normalized, url):
                            links.add(normalized)
                except:
                    continue
            
            # Also extract links from JavaScript variables (basic)
            try:
                js_links = self.driver.execute_script("""
                    var links = [];
                    var scripts = document.getElementsByTagName('script');
                    for(var i = 0; i < scripts.length; i++) {
                        var content = scripts[i].innerHTML;
                        var matches = content.match(/['"](https?:\/\/[^'"]+)['"]/g);
                        if(matches) {
                            for(var j = 0; j < matches.length; j++) {
                                links.push(matches[j].replace(/['"]/g, ''));
                            }
                        }
                    }
                    return links;
                """)
                
                for js_link in js_links or []:
                    if self._is_valid_url(js_link, url):
                        links.add(self._normalize_url(js_link))
                        
            except Exception as e:
                logger.debug(f"JavaScript link extraction failed: {e}")
            
            logger.info(f"✅ Extracted {len(links)} valid links from {url}")
            
        except TimeoutException:
            logger.warning(f"⏰ Timeout loading {url}")
        except Exception as e:
            logger.warning(f"❌ Selenium extraction failed for {url}: {e}")
            
        return links
    
    def _extract_links_requests(self, url: str) -> Set[str]:
        """Fallback link extraction using requests"""
        links = set()
        try:
            response = self.session.get(url, timeout=self.config.timeout)
            response.raise_for_status()
            
            if 'text/html' not in response.headers.get('content-type', '').lower():
                return links
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            for link in soup.find_all('a', href=True):
                href = link.get('href')
                if href:
                    absolute_url = urljoin(url, href)
                    normalized = self._normalize_url(absolute_url)
                    if self._is_valid_url(normalized, url):
                        links.add(normalized)
                        
        except Exception as e:
            logger.warning(f"Requests extraction failed for {url}: {e}")
            
        return links
    
    def _find_sitemap_urls(self, base_url: str) -> List[str]:
        """Find sitemap URLs"""
        sitemap_urls = []
        
        # Check robots.txt
        try:
            robots_url = urljoin(base_url, '/robots.txt')
            response = self.session.get(robots_url, timeout=10)
            if response.status_code == 200:
                for line in response.text.split('\n'):
                    line = line.strip().lower()
                    if line.startswith('sitemap:'):
                        sitemap_url = line.split(':', 1)[1].strip()
                        sitemap_urls.append(sitemap_url)
        except:
            pass
        
        # Common locations
        common_sitemaps = ['/sitemap.xml', '/sitemap_index.xml', '/sitemaps.xml']
        for path in common_sitemaps:
            test_url = urljoin(base_url, path)
            try:
                response = self.session.head(test_url, timeout=5)
                if response.status_code == 200:
                    sitemap_urls.append(test_url)
            except:
                continue
                
        return list(set(sitemap_urls))
    
    def _parse_sitemap(self, sitemap_url: str) -> Set[str]:
        """Parse XML sitemap"""
        urls = set()
        try:
            response = self.session.get(sitemap_url, timeout=15)
            response.raise_for_status()
            
            # Check if it's actually XML
            content_type = response.headers.get('content-type', '').lower()
            if 'xml' not in content_type and 'text/plain' not in content_type:
                logger.warning(f"Sitemap {sitemap_url} is not XML: {content_type}")
                return urls
            
            try:
                root = ET.fromstring(response.content)
                
                # Handle sitemap index
                for sitemap in root.findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}sitemap'):
                    loc = sitemap.find('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')
                    if loc is not None and loc.text:
                        urls.update(self._parse_sitemap(loc.text))
                
                # Handle regular sitemap
                for url_elem in root.findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}url'):
                    loc = url_elem.find('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')
                    if loc is not None and loc.text:
                        urls.add(loc.text.strip())
                        
                logger.info(f"✅ Parsed {len(urls)} URLs from sitemap: {sitemap_url}")
                
            except ET.ParseError as e:
                logger.warning(f"XML parsing failed for {sitemap_url}: {e}")
                # Try as text sitemap
                for line in response.text.split('\n'):
                    line = line.strip()
                    if line.startswith('http'):
                        urls.add(line)
                        
        except Exception as e:
            logger.warning(f"Failed to parse sitemap {sitemap_url}: {e}")
            
        return urls
    
    def generate_sitemap(self, start_url: str) -> Dict:
        """Main sitemap generation function"""
        logger.info(f"🚀 Starting enhanced sitemap generation for: {start_url}")
        start_time = time.time()
        
        # Setup
        selenium_ready = self._setup_selenium()
        base_domain = f"{urlparse(start_url).scheme}://{urlparse(start_url).netloc}"
        
        self.discovered_urls.add(self._normalize_url(start_url))
        
        # Find and parse sitemaps
        sitemap_urls = self._find_sitemap_urls(base_domain)
        sitemap_found_urls = set()
        
        for sitemap_url in sitemap_urls:
            sitemap_found_urls.update(self._parse_sitemap(sitemap_url))
        
        valid_sitemap_urls = {
            self._normalize_url(url) for url in sitemap_found_urls 
            if self._is_valid_url(url, base_domain)
        }
        self.discovered_urls.update(valid_sitemap_urls)
        
        logger.info(f"📊 Found {len(valid_sitemap_urls)} URLs from sitemaps")
        
        # Crawl pages
        urls_to_crawl = [start_url]
        current_depth = 0
        
        while urls_to_crawl and current_depth <= self.config.max_depth and len(self.discovered_urls) < self.config.max_pages:
            next_urls = []
            
            for url in urls_to_crawl[:10]:  # Process in smaller batches
                if len(self.discovered_urls) >= self.config.max_pages:
                    break
                    
                if url in self.visited_urls:
                    continue
                    
                self.visited_urls.add(url)
                
                # Try Selenium first, fallback to requests
                if selenium_ready and self.driver:
                    page_links = self._extract_links_selenium(url)
                else:
                    page_links = self._extract_links_requests(url)
                
                # Add new links
                new_links = page_links - self.discovered_urls
                self.discovered_urls.update(new_links)
                
                # Add some for next depth
                for link in list(new_links)[:5]:
                    if link not in self.visited_urls and len(next_urls) < 20:
                        next_urls.append(link)
                
                time.sleep(self.config.delay)
            
            urls_to_crawl = next_urls
            current_depth += 1
            
            logger.info(f"📈 Completed depth {current_depth-1}. Total URLs: {len(self.discovered_urls)}")
        
        # Cleanup
        self._cleanup_selenium()
        
        # Results
        total_time = time.time() - start_time
        result = {
            'success': True,
            'links': sorted(list(self.discovered_urls)),
            'stats': {
                'total_urls': len(self.discovered_urls),
                'urls_from_sitemap': len(valid_sitemap_urls),
                'urls_from_crawling': len(self.discovered_urls) - len(valid_sitemap_urls),
                'pages_visited': len(self.visited_urls),
                'execution_time': round(total_time, 2),
                'max_depth_reached': current_depth - 1,
                'selenium_used': selenium_ready,
                'timestamp': datetime.now().isoformat()
            }
        }
        
        logger.info(f"🎉 Sitemap generation completed in {total_time:.2f}s")
        logger.info(f"📊 Total URLs found: {len(self.discovered_urls)}")
        
        return result

class SitemapServer:
    """Enhanced server with better CSR support"""
    
    def __init__(self):
        self.app = Flask(__name__)
        self.target_url = os.getenv('TARGET_WEBSITE_URL', 'https://droplinked.com/')
        self.api_key = os.getenv('X_API_KEY', 'your-secret-api-key-here')
        self.port = int(os.getenv('SERVER_PORT', '8547'))
        self.data_dir = Path('sitemap_data')
        self.data_dir.mkdir(exist_ok=True)
        
        self.generator = EnhancedSitemapGenerator(CrawlConfig(
            max_depth=3,
            max_pages=300,
            delay=2.0,
            use_selenium=True,
            headless=True
        ))
        
        self.latest_sitemap_path = None
        self.latest_report_path = None
        self.last_update = None
        
        self._setup_routes()
        self._setup_scheduler()
    
    def _require_api_key(self, f):
        """API key authentication decorator"""
        @wraps(f)
        def decorated_function(*args, **kwargs):
            provided_key = request.headers.get('x-api-key')
            if not provided_key or provided_key != self.api_key:
                logger.warning(f"Unauthorized access from {request.remote_addr}")
                raise Unauthorized('Invalid API key')
            return f(*args, **kwargs)
        return decorated_function
    
    def _setup_routes(self):
        """Setup Flask routes"""
        
        @self.app.route('/sitemap', methods=['GET'])
        @self._require_api_key
        def get_sitemap():
            if not self.latest_sitemap_path or not self.latest_sitemap_path.exists():
                return jsonify({
                    'error': 'No sitemap available yet',
                    'message': 'Sitemap generation may still be in progress'
                }), 404
            
            return send_file(
                self.latest_sitemap_path,
                as_attachment=True,
                download_name='sitemap.xml',
                mimetype='application/xml'
            )
        
        @self.app.route('/sitemap/info', methods=['GET'])
        @self._require_api_key
        def get_sitemap_info():
            if not self.latest_report_path or not self.latest_report_path.exists():
                return jsonify({
                    'error': 'No sitemap information available',
                    'message': 'Sitemap generation may still be in progress'
                }), 404
            
            with open(self.latest_report_path, 'r', encoding='utf-8') as f:
                report = json.load(f)
            
            return jsonify({
                'status': 'success',
                'last_updated': self.last_update,
                'sitemap_stats': report['stats'],
                'sitemap_url': '/sitemap',
                'sample_urls': report['links'][:15]
            })
        
        @self.app.route('/health', methods=['GET'])
        def health_check():
            return jsonify({
                'status': 'healthy',
                'service': 'Enhanced Sitemap Generator Server',
                'last_update': self.last_update,
                'selenium_available': SELENIUM_AVAILABLE,
                'target_url': self.target_url
            })
        
        @self.app.errorhandler(Unauthorized)
        def handle_unauthorized(e):
            return jsonify({'error': 'Unauthorized'}), 401
    
    def generate_and_save_sitemap(self):
        """Generate and save sitemap"""
        try:
            logger.info("🔄 Starting scheduled sitemap generation...")
            
            result = self.generator.generate_sitemap(self.target_url)
            
            if not result['success']:
                logger.error("❌ Sitemap generation failed")
                return
            
            # Save files
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            sitemap_path = self.data_dir / f"sitemap_{timestamp}.xml"
            report_path = self.data_dir / f"report_{timestamp}.json"
            
            # Create XML
            xml_content = self._create_xml_sitemap(result['links'])
            with open(sitemap_path, 'w', encoding='utf-8') as f:
                f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
                f.write(xml_content)
            
            # Save report
            with open(report_path, 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            
            self.latest_sitemap_path = sitemap_path
            self.latest_report_path = report_path
            self.last_update = datetime.now().isoformat()
            
            # Cleanup old files
            self._cleanup_old_files()
            
            logger.info(f"✅ Sitemap generation completed successfully!")
            logger.info(f"📁 Files: {sitemap_path}, {report_path}")
            logger.info(f"📊 Total URLs: {result['stats']['total_urls']}")
            logger.info(f"🤖 Selenium used: {result['stats']['selenium_used']}")
            
        except Exception as e:
            logger.error(f"❌ Error during sitemap generation: {e}")
    
    def _create_xml_sitemap(self, urls: List[str]) -> str:
        """Create XML sitemap"""
        urlset = ET.Element("urlset")
        urlset.set("xmlns", "http://www.sitemaps.org/schemas/sitemap/0.9")
        
        today = datetime.now().strftime("%Y-%m-%d")
        
        for url in urls:
            url_element = ET.SubElement(urlset, "url")
            
            loc = ET.SubElement(url_element, "loc")
            loc.text = url
            
            lastmod = ET.SubElement(url_element, "lastmod")
            lastmod.text = today
            
            changefreq = ET.SubElement(url_element, "changefreq")
            changefreq.text = "weekly"
            
            priority = ET.SubElement(url_element, "priority")
            priority.text = "0.5"
        
        return ET.tostring(urlset, encoding="unicode", method="xml")
    
    def _cleanup_old_files(self):
        """Clean up old files"""
        try:
            for pattern in ["sitemap_*.xml", "report_*.json"]:
                files = sorted(self.data_dir.glob(pattern))
                for old_file in files[:-5]:  # Keep latest 5
                    old_file.unlink()
        except Exception as e:
            logger.warning(f"Cleanup error: {e}")
    
    def _setup_scheduler(self):
        """Setup scheduler"""
        schedule.every(24).hours.do(self.generate_and_save_sitemap)
        
        # Run once at startup
        threading.Thread(target=self.generate_and_save_sitemap, daemon=True).start()
        
        def run_scheduler():
            while True:
                schedule.run_pending()
                time.sleep(60)
        
        threading.Thread(target=run_scheduler, daemon=True).start()
        logger.info("📅 Scheduler started - will run every 24 hours")
    
    def run(self):
        """Start server"""
        logger.info(f"🚀 Starting Enhanced Sitemap Server on port {self.port}")
        logger.info(f"🎯 Target: {self.target_url}")
        logger.info(f"🤖 Selenium available: {SELENIUM_AVAILABLE}")
        
        self.app.run(host='0.0.0.0', port=self.port, debug=False, threaded=True)

def signal_handler(sig, frame):
    logger.info("Received shutdown signal, exiting...")
    sys.exit(0)

if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    server = SitemapServer()
    server.run()