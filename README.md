# 🗺️ Enhanced Sitemap Generator

A professional-grade Python web service that generates comprehensive XML sitemaps for websites with advanced support for Client-Side Rendered (CSR) applications using Selenium WebDriver.

## ✨ Features

- **🤖 Selenium Integration**: Full support for JavaScript-heavy and CSR websites
- **📊 Smart Crawling**: Intelligent depth-limited crawling with configurable parameters
- **🗺️ Sitemap Discovery**: Automatic detection and parsing of existing sitemaps
- **🔄 Scheduled Updates**: Automated sitemap regeneration every 24 hours
- **🛡️ API Security**: Secure API endpoints with key-based authentication
- **📈 Detailed Analytics**: Comprehensive crawling statistics and reports
- **🧹 Auto Cleanup**: Automatic cleanup of old sitemap files
- **📝 Professional Logging**: Structured logging with file and console output

## 🚀 Quick Start

### Prerequisites

- Python 3.8+
- Google Chrome browser
- ChromeDriver (for Selenium functionality)

### Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd Fire_Map
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Install Selenium dependencies** (optional but recommended)
   ```bash
   pip install selenium
   ```

4. **Setup environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your configuration
   ```

5. **Run the server**
   ```bash
   python sitemap_server.py
   ```

## ⚙️ Configuration

Create a `.env` file in the project root:

```env
# Target website to generate sitemap for
TARGET_WEBSITE_URL=https://example.com

# API key for secure access
X_API_KEY=your-secret-api-key-here

# Server port (default: 8547)
SERVER_PORT=8547
```

### Advanced Configuration

The crawler can be configured by modifying the `CrawlConfig` parameters in `sitemap_server.py`:

```python
CrawlConfig(
    max_depth=3,        # Maximum crawling depth
    max_pages=300,      # Maximum pages to discover
    delay=2.0,          # Delay between requests (seconds)
    timeout=20,         # Request timeout (seconds)
    use_selenium=True,  # Enable Selenium for CSR sites
    headless=True,      # Run browser in headless mode
    respect_robots=True # Respect robots.txt directives
)
```

## 📡 API Endpoints

All endpoints require the `x-api-key` header with your configured API key.

### Get Sitemap
```http
GET /sitemap
Headers: x-api-key: your-secret-api-key-here
```
Returns the latest generated sitemap as an XML file.

### Get Sitemap Information
```http
GET /sitemap/info
Headers: x-api-key: your-secret-api-key-here
```
Returns detailed statistics about the latest sitemap generation.

**Response Example:**
```json
{
  "status": "success",
  "last_updated": "2024-01-15T10:30:00",
  "sitemap_stats": {
    "total_urls": 245,
    "urls_from_sitemap": 180,
    "urls_from_crawling": 65,
    "pages_visited": 42,
    "execution_time": 125.3,
    "selenium_used": true
  },
  "sample_urls": ["https://example.com/", "..."]
}
```

### Health Check
```http
GET /health
```
Returns server health status (no authentication required).

## 🛠️ Technical Details

### Architecture

- **Flask Web Server**: RESTful API with secure endpoints
- **Selenium WebDriver**: JavaScript execution and dynamic content handling
- **BeautifulSoup**: HTML parsing for traditional websites
- **Threading**: Background task execution and scheduling
- **XML Generation**: Standards-compliant sitemap.xml creation

### Crawling Strategy

1. **Sitemap Discovery**: Checks robots.txt and common sitemap locations
2. **Initial Parsing**: Extracts URLs from existing sitemaps
3. **Depth-First Crawling**: Systematically explores website structure
4. **Duplicate Prevention**: URL normalization and deduplication
5. **Smart Filtering**: Excludes assets, admin pages, and external links

### Selenium Features

- **Anti-Detection**: Configured to avoid bot detection
- **Dynamic Content**: Waits for JavaScript execution
- **Lazy Loading**: Scrolls to trigger content loading
- **Fallback Support**: Graceful degradation to requests-only mode

## 📊 Output Files

The service generates several files in the `sitemap_data/` directory:

- `sitemap_YYYYMMDD_HHMMSS.xml`: Standards-compliant XML sitemap
- `report_YYYYMMDD_HHMMSS.json`: Detailed generation report
- Automatic cleanup keeps the 5 most recent files

## 🔧 Development

### Running in Development Mode

```bash
# Enable debug logging
export FLASK_ENV=development
python sitemap_server.py
```

### Testing

```bash
# Test the health endpoint
curl http://localhost:8547/health

# Test sitemap generation (with API key)
curl -H "x-api-key: your-secret-api-key-here" \
     http://localhost:8547/sitemap/info
```

## 🐳 Docker Support

```dockerfile
FROM python:3.9-slim

# Install Chrome and ChromeDriver
RUN apt-get update && apt-get install -y \
    wget \
    gnupg \
    unzip \
    && wget -q -O - https://dl.google.com/linux/linux_signing_key.pub | apt-key add - \
    && echo "deb [arch=amd64] http://dl.google.com/linux/chrome/deb/ stable main" >> /etc/apt/sources.list.d/google-chrome.list \
    && apt-get update \
    && apt-get install -y google-chrome-stable

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
RUN pip install selenium

COPY . .
EXPOSE 8547
CMD ["python", "sitemap_server.py"]
```

## 🚨 Troubleshooting

### Common Issues

**Selenium WebDriver Issues**
```bash
# Install ChromeDriver manually
wget https://chromedriver.storage.googleapis.com/LATEST_RELEASE
# Follow ChromeDriver installation guide
```

**Permission Errors**
```bash
# Ensure proper file permissions
chmod +x sitemap_server.py
```

**Memory Issues**
- Reduce `max_pages` in configuration
- Increase `delay` between requests
- Use `headless=True` for Selenium

## 📝 Logging

Logs are written to both console and `sitemap_server.log`:

```
2024-01-15 10:30:15 - INFO - 🚀 Starting enhanced sitemap generation
2024-01-15 10:30:16 - INFO - ✅ Selenium WebDriver initialized successfully
2024-01-15 10:32:41 - INFO - 🎉 Sitemap generation completed in 145.3s
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- [Selenium WebDriver](https://selenium.dev/) for JavaScript rendering
- [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) for HTML parsing
- [Flask](https://flask.palletsprojects.com/) for the web framework
- [Schedule](https://schedule.readthedocs.io/) for task scheduling

## 📞 Support

For support, please open an issue in the GitHub repository or contact the development team.

---

**Made with ❤️ for better SEO and website indexing**