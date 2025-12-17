# URL Supervisor

A simple yet efficient application for displaying multiple web URLs in rotation. Perfect for monitoring dashboards from tools like AppDynamics, Dynatrace, Grafana, and other supervision front-ends on a giant screen.

## Features

- 🔄 **Automatic URL Rotation**: Display multiple web pages in sequence
- ⚙️ **YAML Configuration**: Simple, human-readable configuration file
- 🐳 **Docker Deployment**: Run from any laptop with Docker installed
- 📑 **Tab-Based Display**: Each URL opens in its own Chrome tab
- ⏱️ **Configurable Duration**: Set display time per URL or use default
- 🔐 **Automated Login**: Fill forms, click buttons, navigate through multi-step workflows
- 🚫 **Auto-Dismiss Popups**: Automatically click "OK", "Accept", and cookie consent buttons
- 🔒 **Secure Credentials**: Environment variable support for passwords (never hardcode secrets)
- 📝 **Error Logging**: Track failures and issues
- 🌐 **Chrome Browser**: Uses Chromium via Playwright for modern web support
- 🔃 **Auto-Refresh Pages**: Automatically refresh page content at configurable intervals
- ⏸️ **Pause/Resume**: Toggle rotation pause with Unix signals (SIGUSR1)
- 🔥 **Config Hot-Reload**: Changes to config.yaml are automatically applied without restart
- ✅ **Config Validation**: Clear error messages on startup if configuration is invalid
- ⏭️ **Skip Failed URLs**: Option to skip URLs that fail to load instead of showing empty tabs

## Quick Start

### Prerequisites

- Docker and Docker Compose installed
- X11 server (for GUI display)

### Installation

1. **Clone or download this repository**

2. **Edit the configuration file** (`config.yaml`):
   ```yaml
   default_duration: 30  # Default display time in seconds

   urls:
     - name: "My Dashboard"
       url: "https://my-dashboard.example.com"
       duration: 45  # Optional: override default

     - name: "Another Dashboard"
       url: "https://another-dashboard.example.com"
       # Uses default_duration if not specified
   ```

3. **Allow Docker to access your display** (Linux):
   ```bash
   xhost +local:docker
   ```

4. **Build and run**:
   ```bash
   docker-compose up --build
   ```

The application will:
- Open Chrome with all configured URLs in separate tabs
- Start rotating through them, displaying each for the configured duration
- Log all activity to `./logs/supervisor.log`

## Configuration

### config.yaml Structure

```yaml
# Default duration for each URL (in seconds)
default_duration: 30

# List of URLs to display
urls:
  - name: "Dashboard Name"        # Display name (for logging)
    url: "https://example.com"    # URL to display
    duration: 60                  # Optional: override default_duration

  - name: "Another Dashboard"
    url: "https://another.example.com"
    # duration not specified - uses default_duration
```

### Example Configurations

**Basic monitoring setup:**
```yaml
default_duration: 30

urls:
  - name: "AppDynamics"
    url: "https://appdynamics.internal/dashboard"

  - name: "Dynatrace"
    url: "https://dynatrace.internal/dashboard"

  - name: "Grafana Metrics"
    url: "https://grafana.internal/d/main"
    duration: 60  # Longer display time
```

### Auto-Dismiss Configuration

The application can automatically dismiss popups, cookie banners, and dialogs by clicking buttons like "OK", "Accept", or "I agree".

**Enable auto-dismiss:**
```yaml
auto_dismiss:
  enabled: true
  check_interval: 5  # Check every 5 seconds

  patterns:
    # Click buttons containing specific text
    - type: text
      text: "Accept"
      timeout: 1000

    - type: text
      text: "OK"
      timeout: 1000

    # Click elements using CSS selector
    - type: css
      selector: "#cookieConsentAccept"
      timeout: 1000

    # Click elements using XPath
    - type: xpath
      selector: "//button[contains(@class, 'cookie-accept')]"
      timeout: 1000
```

**Pattern Types:**

- **text**: Clicks buttons/links containing specific text (searches `<button>`, `<a>`, and elements with `role="button"`)
- **css**: Clicks element matching a CSS selector
- **xpath**: Clicks element matching an XPath expression

**Built-in Patterns:**

The default configuration includes common patterns for:
- "Accept", "Accept all", "Allow all cookies"
- "OK", "I agree", "Got it", "Continue"
- Multi-language support: "Accepter" (French), "Aceptar" (Spanish)

**Disable auto-dismiss:**
```yaml
auto_dismiss:
  enabled: false
```

**Tips:**
- Use browser DevTools to find CSS selectors or XPath for specific elements
- Short timeouts (1000ms) prevent waiting too long for non-existent popups
- The monitor runs in the background on all tabs continuously
- Dismissals are logged for tracking

### Per-URL Actions (Login & Navigation)

The application supports automated actions for each URL, perfect for logging into dashboards and navigating to specific pages.

**Example: Login to protected dashboard**
```yaml
urls:
  - name: "AppDynamics Dashboard"
    url: "https://appdynamics.internal/login"
    duration: 60
    actions:
      # Fill username
      - type: fill
        selector: "#username"
        value: "admin@company.com"

      # Fill password (from environment variable)
      - type: fill
        selector: "#password"
        value: "${APPDYNAMICS_PASSWORD}"

      # Click login button
      - type: click
        selector: "button[type='submit']"
        wait_after: 1000

      # Wait for dashboard to load
      - type: wait
        selector: ".dashboard-container"
        timeout: 10000

      # Optional: Navigate to metrics page
      - type: click
        selector: "a[href='/metrics']"
```

**Action Types:**

1. **`fill`** - Fill input fields (username, password, search, etc.)
   ```yaml
   - type: fill
     selector: "#email"           # CSS selector
     value: "user@example.com"    # Text to enter
     timeout: 5000                # Optional (default: 5000ms)
   ```

2. **`click`** - Click buttons, links, or any element
   ```yaml
   - type: click
     selector: "button.submit"    # CSS selector
     timeout: 5000                # Optional (default: 5000ms)
     wait_after: 1000             # Optional wait after click (default: 500ms)
   ```

3. **`wait`** - Wait for an element to appear (useful after login/navigation)
   ```yaml
   - type: wait
     selector: ".dashboard-loaded" # CSS selector to wait for
     timeout: 10000                # Optional (default: 10000ms)
   ```

4. **`wait_time`** - Simple delay (when you can't wait for a specific element)
   ```yaml
   - type: wait_time
     duration: 2000               # Wait 2 seconds
   ```

5. **`select`** - Select dropdown option
   ```yaml
   - type: select
     selector: "#region"          # CSS selector for <select>
     value: "Europe"              # Option text or value
     timeout: 5000                # Optional (default: 5000ms)
   ```

**Environment Variables (for Credentials):**

Never hardcode passwords in config.yaml! Use environment variables instead:

1. **Create `.env` file** (copy from `.env.example`):
   ```bash
   cp .env.example .env
   ```

2. **Edit `.env`** file:
   ```env
   DASHBOARD_PASSWORD=your-secret-password
   APPDYNAMICS_PASSWORD=another-secret
   ```

3. **Use in config.yaml**:
   ```yaml
   - type: fill
     selector: "#password"
     value: "${DASHBOARD_PASSWORD}"
   ```

4. **Run with environment file**:
   ```bash
   docker-compose up  # Automatically loads .env file
   ```

   Or pass directly:
   ```bash
   DASHBOARD_PASSWORD=secret docker-compose up
   ```

**Finding CSS Selectors:**

1. Open the login page in Chrome
2. Press F12 to open DevTools
3. Click the "Select element" tool (top-left arrow icon)
4. Click on the field/button you want to interact with
5. In the Elements tab, right-click the highlighted HTML
6. Select: Copy → Copy selector
7. Paste into your config.yaml

**Common Selectors:**
- By ID: `#username`, `#password`
- By name: `input[name='email']`
- By type: `button[type='submit']`
- By class: `.login-button`, `.submit-btn`
- By text: `button:has-text("Sign In")`

**Tips:**
- Actions execute in order, sequentially
- If an action fails, the sequence stops (prevents incorrect logins)
- Use `wait` after `click` for page transitions
- Use `wait_time` as a last resort (element waiting is more reliable)
- Test selectors in browser console: `document.querySelector("#username")`

### Auto-Refresh Pages

Keep dashboard content fresh by automatically refreshing pages at specified intervals.

**Configuration:**
```yaml
urls:
  - name: "Live Metrics"
    url: "https://grafana.internal/dashboard"
    duration: 30
    refresh_interval: 120  # Refresh every 2 minutes
```

**Notes:**
- `refresh_interval` is in seconds
- Refresh happens in the background, even when the tab is not displayed
- Actions (like login) are re-executed after each refresh
- Only add to URLs that need fresh data (avoid unnecessary refreshes)

### Skip Failed URLs

Skip URLs that fail to load instead of displaying empty tabs.

**Configuration:**
```yaml
skip_on_error: true  # Add at the top level

urls:
  - name: "Main Dashboard"
    url: "https://dashboard.internal"
    # ...
```

**Behavior when `skip_on_error: true`:**
- Failed URLs are skipped during rotation
- Rotation continues with remaining working URLs
- Failed URLs are logged for troubleshooting
- Refreshed pages that recover will be included again

**Behavior when `skip_on_error: false` (default):**
- Failed URLs show an empty/error tab
- All tabs are included in rotation

### Pause/Resume Rotation

Pause and resume URL rotation using Unix signals.

**Pause/Resume with SIGUSR1:**
```bash
# Find the process ID
docker-compose exec supervisor pgrep -f "python main.py"
# Or from host: docker exec <container> pgrep -f "python main.py"

# Toggle pause/resume
kill -USR1 <pid>
```

**Behavior:**
- Sending SIGUSR1 toggles between paused and running states
- When paused, the current URL stays displayed
- When resumed, rotation continues from where it left off
- State changes are logged

### Config Hot-Reload

The application watches for changes to `config.yaml` and automatically reloads configuration.

**Automatic Reload:**
- Changes are detected within 2 seconds
- Durations and refresh intervals update immediately
- No restart required for timing changes

**Manual Reload with SIGHUP:**
```bash
# Force config reload
kill -HUP <pid>
```

**What can be hot-reloaded:**
- `default_duration`
- Per-URL `duration`
- Per-URL `refresh_interval`
- `skip_on_error`
- `auto_dismiss` settings

**What requires restart:**
- Adding/removing URLs
- Changing URL addresses
- Modifying actions

### Config Validation

The configuration file is validated on startup with clear error messages.

**Validated items:**
- Required fields (`urls` list)
- URL format (must start with `http://` or `https://`)
- Durations (must be positive numbers)
- Action types and required fields
- Auto-dismiss configuration

**Example error output:**
```
============================================================
CONFIGURATION VALIDATION FAILED
============================================================
  ✗ URL 'My Dashboard': missing required field 'url'
  ✗ URL 'Grafana': duration must be a positive number
  ✗ URL 'AppDynamics': action 2 (fill) missing required field 'selector'
============================================================
Please fix the errors in /app/config.yaml
```

## Usage

### Start the Supervisor

```bash
docker-compose up
```

### Run in background

```bash
docker-compose up -d
```

### Stop the Supervisor

```bash
docker-compose down
```

Or press `Ctrl+C` in the terminal

### View logs

```bash
# Real-time logs
docker-compose logs -f

# Or check the log file
tail -f logs/supervisor.log
```

## Architecture

```
supervisor/
├── main.py              # Main application logic
├── config.yaml          # URL configuration
├── requirements.txt     # Python dependencies
├── Dockerfile           # Container definition
├── docker-compose.yml   # Docker orchestration
├── logs/                # Application logs
└── README.md           # This file
```

### Technology Stack

- **Python 3**: Application runtime
- **Playwright**: Browser automation and control
- **Chromium**: Modern web browser engine
- **Docker**: Containerization and deployment
- **PyYAML**: Configuration parsing

## Troubleshooting

### Display Issues (Linux)

If the browser doesn't appear:

```bash
# Allow local Docker containers to access X server
xhost +local:docker

# Check DISPLAY environment variable
echo $DISPLAY
```

### Permission Errors

```bash
# Ensure logs directory is writable
mkdir -p logs
chmod 777 logs
```

### Browser Fails to Start

Check Docker has enough shared memory:
- The `docker-compose.yml` sets `shm_size: 2gb`
- Ensure your Docker has at least 4GB RAM allocated

### URL Load Failures

Check the logs for specific errors:
```bash
tail -f logs/supervisor.log
```

Common issues:
- Network connectivity
- Invalid URLs
- SSL certificate errors (automatically ignored in current config)
- Timeout (default: 30 seconds)

## Future Enhancements (V2)

**Completed:**
- [x] Auto-refresh pages while displayed
- [x] Config hot-reload without restart
- [x] Pause/resume rotation
- [x] Skip failed URLs option
- [x] Config validation on startup

**Planned:**
- [ ] Multiple Chrome windows positioned on giant screen
- [ ] Per-window YAML configuration sections
- [ ] Window positioning and sizing control
- [ ] Health checks and monitoring
- [ ] Web UI for configuration
- [ ] Scheduled rotations (time-based URL selection)
- [ ] Notifications on page load failure (Slack/webhook)

## Development

### Local Development (without Docker)

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

2. **Run the application**:
   ```bash
   python main.py
   ```

### Customization

The application is designed to be simple and modifiable. Key files:

- `main.py`: Core rotation logic (~530 lines)
- `config.yaml`: URL configuration
- `Dockerfile`: Container setup

## License

MIT License - feel free to use and modify for your needs.

## Support

For issues or questions:
1. Check the logs: `logs/supervisor.log`
2. Review configuration: ensure `config.yaml` is valid YAML
3. Verify Docker setup: `docker-compose config`

## Comparison with Alternatives

| Feature | URL Supervisor | Anthias (Screenly OSE) |
|---------|----------------|------------------------|
| Containers | 1 | 7 |
| Image Size | ~150 MB | ~2-3 GB |
| RAM Usage | <500 MB | 2+ GB |
| Tab Support | ✅ Yes | ❌ Full-screen only |
| Multi-Window (V2) | ✅ Planned | ❌ Not supported |
| YAML Config | ✅ Primary | ⚠️ API/UI primary |
| Setup Time | 5 minutes | 1-2 hours |
| Complexity | Simple | Complex |

---

**Built for simplicity and efficiency. Perfect for dashboard supervision on giant screens.**
