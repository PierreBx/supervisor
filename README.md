# URL Supervisor

A simple yet efficient application for displaying multiple web URLs in rotation. Perfect for monitoring dashboards from tools like AppDynamics, Dynatrace, Grafana, and other supervision front-ends on a giant screen.

## Features

- 🔄 **Automatic URL Rotation**: Display multiple web pages in sequence
- ⚙️ **YAML Configuration**: Simple, human-readable configuration file
- 🐳 **Docker Deployment**: Run from any laptop with Docker installed
- 📑 **Tab-Based Display**: Each URL opens in its own Chrome tab
- ⏱️ **Configurable Duration**: Set display time per URL or use default
- 📝 **Error Logging**: Track failures and issues
- 🌐 **Chrome Browser**: Uses Chromium via Playwright for modern web support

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

- [ ] Multiple Chrome windows positioned on giant screen
- [ ] Per-window YAML configuration sections
- [ ] Window positioning and sizing control
- [ ] Authentication support for protected pages
- [ ] Auto-refresh pages while displayed
- [ ] Health checks and monitoring
- [ ] Web UI for configuration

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

- `main.py`: Core rotation logic (~180 lines)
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
