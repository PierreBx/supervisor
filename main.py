#!/usr/bin/env python3
"""
URL Supervisor - Display multiple URLs in rotation
A simple yet efficient app for supervising applications by displaying
web pages from different monitoring tools.
"""

import asyncio
import logging
import os
import re
import signal
import sys
import time
from pathlib import Path
from typing import List, Dict, Any, Optional

import yaml
from playwright.async_api import async_playwright, Browser, Page, BrowserContext

# Schema for config validation
CONFIG_SCHEMA = {
    'required_fields': ['urls'],
    'optional_fields': ['default_duration', 'auto_dismiss', 'skip_on_error'],
    'url_required_fields': ['url'],
    'url_optional_fields': ['name', 'duration', 'actions', 'refresh_interval'],
    'action_types': ['fill', 'click', 'wait', 'wait_time', 'select'],
    'action_required_fields': {
        'fill': ['selector', 'value'],
        'click': ['selector'],
        'wait': ['selector'],
        'wait_time': ['duration'],
        'select': ['selector', 'value'],
    },
}

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/app/logs/supervisor.log')
    ]
)
logger = logging.getLogger(__name__)


class URLSupervisor:
    """Manages URL rotation and display in browser tabs"""

    def __init__(self, config_path: str = '/app/config.yaml'):
        self.config_path = config_path
        self.config = self._load_config()
        self._validate_config()
        self.browser: Browser = None
        self.context: BrowserContext = None
        self.pages: List[Page] = []
        self.page_load_success: List[bool] = []  # Track which pages loaded successfully
        self.dismissal_task = None
        self.refresh_task = None
        self.config_watch_task = None
        self.running = False
        self.paused = False
        self.config_mtime: float = 0  # Last modification time of config file
        self._setup_signal_handlers()

    def _load_config(self) -> Dict:
        """Load configuration from YAML file"""
        try:
            config_file = Path(self.config_path)
            if not config_file.exists():
                logger.error(f"Configuration file not found: {self.config_path}")
                sys.exit(1)

            with open(config_file, 'r') as f:
                config = yaml.safe_load(f)

            logger.info(f"Loaded configuration from {self.config_path}")
            return config
        except Exception as e:
            logger.error(f"Failed to load configuration: {e}")
            sys.exit(1)

    def _validate_config(self) -> None:
        """Validate configuration schema on startup"""
        errors = []

        # Check required top-level fields
        for field in CONFIG_SCHEMA['required_fields']:
            if field not in self.config:
                errors.append(f"Missing required field: '{field}'")

        # Check urls is a non-empty list
        urls = self.config.get('urls', [])
        if not isinstance(urls, list):
            errors.append("'urls' must be a list")
        elif len(urls) == 0:
            errors.append("'urls' list cannot be empty")
        else:
            # Validate each URL entry
            for idx, url_config in enumerate(urls):
                if not isinstance(url_config, dict):
                    errors.append(f"URL entry {idx + 1}: must be a dictionary")
                    continue

                # Check required URL fields
                for field in CONFIG_SCHEMA['url_required_fields']:
                    if field not in url_config:
                        name = url_config.get('name', f'Entry {idx + 1}')
                        errors.append(f"URL '{name}': missing required field '{field}'")

                # Validate URL format
                url = url_config.get('url', '')
                if url and not (url.startswith('http://') or url.startswith('https://')):
                    name = url_config.get('name', f'Entry {idx + 1}')
                    errors.append(f"URL '{name}': url must start with http:// or https://")

                # Validate duration
                duration = url_config.get('duration')
                if duration is not None and (not isinstance(duration, (int, float)) or duration <= 0):
                    name = url_config.get('name', f'Entry {idx + 1}')
                    errors.append(f"URL '{name}': duration must be a positive number")

                # Validate refresh_interval
                refresh_interval = url_config.get('refresh_interval')
                if refresh_interval is not None and (not isinstance(refresh_interval, (int, float)) or refresh_interval <= 0):
                    name = url_config.get('name', f'Entry {idx + 1}')
                    errors.append(f"URL '{name}': refresh_interval must be a positive number")

                # Validate actions if present
                actions = url_config.get('actions', [])
                if actions and not isinstance(actions, list):
                    name = url_config.get('name', f'Entry {idx + 1}')
                    errors.append(f"URL '{name}': actions must be a list")
                elif actions:
                    for action_idx, action in enumerate(actions):
                        if not isinstance(action, dict):
                            name = url_config.get('name', f'Entry {idx + 1}')
                            errors.append(f"URL '{name}': action {action_idx + 1} must be a dictionary")
                            continue

                        action_type = action.get('type')
                        if not action_type:
                            name = url_config.get('name', f'Entry {idx + 1}')
                            errors.append(f"URL '{name}': action {action_idx + 1} missing 'type' field")
                        elif action_type not in CONFIG_SCHEMA['action_types']:
                            name = url_config.get('name', f'Entry {idx + 1}')
                            errors.append(f"URL '{name}': action {action_idx + 1} has invalid type '{action_type}'. Valid types: {CONFIG_SCHEMA['action_types']}")
                        else:
                            # Check required fields for this action type
                            required = CONFIG_SCHEMA['action_required_fields'].get(action_type, [])
                            for field in required:
                                if field not in action:
                                    name = url_config.get('name', f'Entry {idx + 1}')
                                    errors.append(f"URL '{name}': action {action_idx + 1} ({action_type}) missing required field '{field}'")

        # Validate default_duration
        default_duration = self.config.get('default_duration')
        if default_duration is not None and (not isinstance(default_duration, (int, float)) or default_duration <= 0):
            errors.append("'default_duration' must be a positive number")

        # Validate auto_dismiss if present
        auto_dismiss = self.config.get('auto_dismiss')
        if auto_dismiss is not None:
            if not isinstance(auto_dismiss, dict):
                errors.append("'auto_dismiss' must be a dictionary")
            else:
                check_interval = auto_dismiss.get('check_interval')
                if check_interval is not None and (not isinstance(check_interval, (int, float)) or check_interval <= 0):
                    errors.append("'auto_dismiss.check_interval' must be a positive number")

        # Report errors
        if errors:
            logger.error("=" * 60)
            logger.error("CONFIGURATION VALIDATION FAILED")
            logger.error("=" * 60)
            for error in errors:
                logger.error(f"  ✗ {error}")
            logger.error("=" * 60)
            logger.error(f"Please fix the errors in {self.config_path}")
            sys.exit(1)

        logger.info("Configuration validation passed ✓")

    def _setup_signal_handlers(self) -> None:
        """Setup signal handlers for pause/resume (SIGUSR1) and reload (SIGHUP)"""
        def toggle_pause(signum, frame):
            self.paused = not self.paused
            state = "PAUSED" if self.paused else "RESUMED"
            logger.info(f"Rotation {state} (received SIGUSR1)")

        def reload_config(signum, frame):
            logger.info("Received SIGHUP - config will be reloaded on next cycle")
            # Set flag to reload config (actual reload happens in main loop)
            self._reload_requested = True

        # Register signal handlers (Unix only)
        if hasattr(signal, 'SIGUSR1'):
            signal.signal(signal.SIGUSR1, toggle_pause)
            logger.info("Pause/Resume: Send SIGUSR1 to toggle (kill -USR1 <pid>)")

        if hasattr(signal, 'SIGHUP'):
            signal.signal(signal.SIGHUP, reload_config)
            logger.info("Config reload: Send SIGHUP to reload (kill -HUP <pid>)")

        self._reload_requested = False

    def _substitute_env_vars(self, value: str) -> str:
        """Substitute environment variables in value string

        Supports ${VAR_NAME} syntax
        Example: "${PASSWORD}" -> value of PASSWORD environment variable
        """
        if not isinstance(value, str):
            return value

        def replace_var(match):
            var_name = match.group(1)
            env_value = os.environ.get(var_name)
            if env_value is None:
                logger.warning(f"Environment variable '{var_name}' not found, using empty string")
                return ""
            return env_value

        return re.sub(r'\$\{([^}]+)\}', replace_var, value)

    async def execute_action(self, page: Page, action: Dict[str, Any], url_name: str):
        """Execute a single action on a page

        Supported action types:
        - fill: Fill an input field
        - click: Click an element
        - wait: Wait for an element to appear
        - wait_time: Wait for a specific duration
        - select: Select an option from dropdown
        """
        action_type = action.get('type')

        try:
            if action_type == 'fill':
                selector = action.get('selector')
                value = self._substitute_env_vars(action.get('value', ''))
                timeout = action.get('timeout', 5000)

                logger.info(f"[{url_name}] Filling field '{selector}'")
                await page.fill(selector, value, timeout=timeout)

            elif action_type == 'click':
                selector = action.get('selector')
                timeout = action.get('timeout', 5000)
                wait_after = action.get('wait_after', 500)

                logger.info(f"[{url_name}] Clicking element '{selector}'")
                await page.click(selector, timeout=timeout)
                await asyncio.sleep(wait_after / 1000)  # Convert ms to seconds

            elif action_type == 'wait':
                selector = action.get('selector')
                timeout = action.get('timeout', 10000)

                logger.info(f"[{url_name}] Waiting for element '{selector}'")
                await page.wait_for_selector(selector, timeout=timeout, state='visible')

            elif action_type == 'wait_time':
                duration = action.get('duration', 1000)

                logger.info(f"[{url_name}] Waiting for {duration}ms")
                await asyncio.sleep(duration / 1000)

            elif action_type == 'select':
                selector = action.get('selector')
                value = self._substitute_env_vars(action.get('value', ''))
                timeout = action.get('timeout', 5000)

                logger.info(f"[{url_name}] Selecting '{value}' in '{selector}'")
                await page.select_option(selector, value, timeout=timeout)

            else:
                logger.warning(f"[{url_name}] Unknown action type: {action_type}")

        except Exception as e:
            logger.error(f"[{url_name}] Failed to execute action {action_type}: {e}")
            raise

    async def execute_actions(self, page: Page, actions: List[Dict[str, Any]], url_name: str):
        """Execute a sequence of actions on a page"""
        if not actions:
            return

        logger.info(f"[{url_name}] Executing {len(actions)} action(s)")

        for idx, action in enumerate(actions, 1):
            try:
                await self.execute_action(page, action, url_name)
            except Exception as e:
                logger.error(f"[{url_name}] Action {idx} failed, stopping action sequence: {e}")
                break

        logger.info(f"[{url_name}] Actions completed")

    async def initialize_browser(self):
        """Initialize Playwright browser and create tabs for each URL"""
        try:
            playwright = await async_playwright().start()

            # Launch Chrome browser
            self.browser = await playwright.chromium.launch(
                headless=False,
                args=[
                    '--start-maximized',
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--disable-dev-shm-usage'
                ]
            )

            # Create browser context
            self.context = await self.browser.new_context(
                viewport=None,  # Use full screen
                ignore_https_errors=True
            )

            # Create a tab for each URL
            urls = self.config.get('urls', [])
            if not urls:
                logger.error("No URLs configured in config.yaml")
                await self.browser.close()
                sys.exit(1)

            logger.info(f"Creating {len(urls)} tabs for URLs...")

            for idx, url_config in enumerate(urls):
                url = url_config.get('url')
                name = url_config.get('name', f'Tab {idx + 1}')
                actions = url_config.get('actions', [])

                try:
                    page = await self.context.new_page()
                    await page.goto(url, timeout=30000, wait_until='domcontentloaded')
                    logger.info(f"Loaded: {name} - {url}")

                    # Execute actions if configured
                    if actions:
                        await self.execute_actions(page, actions, name)

                    self.pages.append(page)
                    self.page_load_success.append(True)
                except Exception as e:
                    logger.error(f"Failed to load {name} ({url}): {e}")
                    # Create page anyway to maintain tab order (unless skip_on_error)
                    skip_on_error = self.config.get('skip_on_error', False)
                    if skip_on_error:
                        logger.info(f"Skipping {name} due to load error (skip_on_error=true)")
                        self.pages.append(None)  # Placeholder
                        self.page_load_success.append(False)
                    else:
                        page = await self.context.new_page()
                        self.pages.append(page)
                        self.page_load_success.append(False)

            logger.info("Browser initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize browser: {e}")
            sys.exit(1)

    async def auto_dismiss_popups(self, page: Page):
        """Automatically dismiss popups, cookie banners, and dialogs on a page"""
        auto_dismiss = self.config.get('auto_dismiss', {})

        if not auto_dismiss.get('enabled', False):
            return

        patterns = auto_dismiss.get('patterns', [])
        if not patterns:
            return

        for pattern in patterns:
            try:
                pattern_type = pattern.get('type', 'text')
                selector = pattern.get('selector')
                timeout = pattern.get('timeout', 1000)  # Short timeout for popups

                if pattern_type == 'text':
                    # Click button containing specific text
                    text = pattern.get('text')
                    if text:
                        # Try multiple common button selectors
                        for tag in ['button', 'a', 'div[role="button"]', 'span[role="button"]']:
                            try:
                                element = page.locator(f'{tag}:has-text("{text}")').first
                                if await element.is_visible(timeout=timeout):
                                    await element.click(timeout=timeout)
                                    logger.info(f"Dismissed popup: clicked '{text}' button")
                                    await asyncio.sleep(0.5)  # Brief pause after click
                                    break
                            except:
                                continue

                elif pattern_type == 'css':
                    # Click element matching CSS selector
                    if selector:
                        try:
                            element = page.locator(selector).first
                            if await element.is_visible(timeout=timeout):
                                await element.click(timeout=timeout)
                                logger.info(f"Dismissed popup: clicked element '{selector}'")
                                await asyncio.sleep(0.5)
                        except:
                            pass

                elif pattern_type == 'xpath':
                    # Click element matching XPath
                    if selector:
                        try:
                            element = page.locator(f'xpath={selector}').first
                            if await element.is_visible(timeout=timeout):
                                await element.click(timeout=timeout)
                                logger.info(f"Dismissed popup: clicked xpath '{selector}'")
                                await asyncio.sleep(0.5)
                        except:
                            pass

            except Exception as e:
                # Silently ignore errors - popups may not always be present
                pass

    async def dismissal_monitor(self):
        """Background task to continuously monitor and dismiss popups on all pages"""
        auto_dismiss = self.config.get('auto_dismiss', {})

        if not auto_dismiss.get('enabled', False):
            logger.info("Auto-dismiss is disabled")
            return

        check_interval = auto_dismiss.get('check_interval', 5)  # Check every 5 seconds
        logger.info(f"Auto-dismiss monitor started (checking every {check_interval}s)")

        while self.running:
            try:
                for page in self.pages:
                    if page and not page.is_closed():
                        await self.auto_dismiss_popups(page)

                await asyncio.sleep(check_interval)

            except Exception as e:
                logger.error(f"Error in dismissal monitor: {e}")
                await asyncio.sleep(check_interval)

    async def refresh_monitor(self):
        """Background task to refresh pages at their configured intervals"""
        urls = self.config.get('urls', [])

        # Track last refresh time for each URL
        last_refresh = [time.time() for _ in urls]

        # Check if any URL has refresh_interval configured
        has_refresh = any(url_config.get('refresh_interval') for url_config in urls)
        if not has_refresh:
            logger.info("No refresh_interval configured for any URL")
            return

        logger.info("Auto-refresh monitor started")

        while self.running:
            try:
                current_time = time.time()

                for idx, url_config in enumerate(urls):
                    refresh_interval = url_config.get('refresh_interval')
                    if not refresh_interval:
                        continue

                    # Check if it's time to refresh
                    if current_time - last_refresh[idx] >= refresh_interval:
                        page = self.pages[idx]
                        if page and not page.is_closed():
                            name = url_config.get('name', f'Tab {idx + 1}')
                            url = url_config.get('url')
                            try:
                                logger.info(f"Refreshing: {name}")
                                await page.reload(timeout=30000, wait_until='domcontentloaded')

                                # Re-execute actions if configured
                                actions = url_config.get('actions', [])
                                if actions:
                                    await self.execute_actions(page, actions, name)

                                last_refresh[idx] = current_time
                                self.page_load_success[idx] = True
                                logger.info(f"Refreshed: {name}")
                            except Exception as e:
                                logger.error(f"Failed to refresh {name}: {e}")
                                self.page_load_success[idx] = False

                await asyncio.sleep(1)  # Check every second

            except Exception as e:
                logger.error(f"Error in refresh monitor: {e}")
                await asyncio.sleep(1)

    async def config_watcher(self):
        """Background task to watch for config file changes and hot-reload"""
        config_path = Path(self.config_path)

        # Get initial mtime
        try:
            self.config_mtime = config_path.stat().st_mtime
        except Exception as e:
            logger.error(f"Failed to get config file mtime: {e}")
            return

        logger.info("Config hot-reload watcher started")

        while self.running:
            try:
                # Check for manual reload request (via SIGHUP)
                if self._reload_requested:
                    self._reload_requested = False
                    await self._hot_reload_config()

                # Check if file was modified
                current_mtime = config_path.stat().st_mtime
                if current_mtime > self.config_mtime:
                    logger.info("Config file changed, reloading...")
                    self.config_mtime = current_mtime
                    await self._hot_reload_config()

                await asyncio.sleep(2)  # Check every 2 seconds

            except Exception as e:
                logger.error(f"Error in config watcher: {e}")
                await asyncio.sleep(2)

    async def _hot_reload_config(self):
        """Reload configuration without restarting browser"""
        try:
            # Load new config
            config_file = Path(self.config_path)
            with open(config_file, 'r') as f:
                new_config = yaml.safe_load(f)

            # Validate basic structure (don't exit on error for hot reload)
            if 'urls' not in new_config or not new_config.get('urls'):
                logger.error("Hot reload failed: 'urls' is required and cannot be empty")
                return

            # Update config (only safe options that don't require browser restart)
            old_urls = [u.get('url') for u in self.config.get('urls', [])]
            new_urls = [u.get('url') for u in new_config.get('urls', [])]

            if old_urls != new_urls:
                logger.warning("URL list changed - restart required for full effect")
                logger.warning("Only durations and refresh intervals will be updated")

            # Update config
            self.config = new_config
            logger.info("Configuration hot-reloaded successfully")
            logger.info(f"  - default_duration: {self.config.get('default_duration', 30)}s")
            logger.info(f"  - skip_on_error: {self.config.get('skip_on_error', False)}")

        except Exception as e:
            logger.error(f"Failed to hot-reload config: {e}")

    async def rotate_urls(self):
        """Main rotation loop - display each URL for configured duration"""
        urls = self.config.get('urls', [])

        logger.info(f"Starting URL rotation with {len(urls)} URLs")

        # Start background monitors
        self.running = True
        self.dismissal_task = asyncio.create_task(self.dismissal_monitor())
        self.refresh_task = asyncio.create_task(self.refresh_monitor())
        self.config_watch_task = asyncio.create_task(self.config_watcher())

        current_index = 0

        try:
            while True:
                # Re-read config values (they may have been hot-reloaded)
                urls = self.config.get('urls', [])
                default_duration = self.config.get('default_duration', 30)
                skip_on_error = self.config.get('skip_on_error', False)

                # Handle pause state
                if self.paused:
                    logger.debug("Rotation paused, waiting...")
                    await asyncio.sleep(1)
                    continue

                # Skip failed URLs if skip_on_error is enabled
                if skip_on_error and not self.page_load_success[current_index]:
                    logger.debug(f"Skipping failed URL at index {current_index}")
                    current_index = (current_index + 1) % len(urls)
                    continue

                # Skip if page is None (failed load with skip_on_error)
                page = self.pages[current_index]
                if page is None:
                    current_index = (current_index + 1) % len(urls)
                    continue

                url_config = urls[current_index]
                url = url_config.get('url')
                name = url_config.get('name', f'Tab {current_index + 1}')
                duration = url_config.get('duration', default_duration)

                # Bring the current tab to front
                try:
                    await page.bring_to_front()
                    status = "" if self.page_load_success[current_index] else " [LOAD FAILED]"
                    logger.info(f"Displaying: {name} ({url}) for {duration}s{status}")
                except Exception as e:
                    logger.error(f"Failed to display {name}: {e}")

                # Wait for configured duration (check pause state periodically)
                elapsed = 0
                while elapsed < duration:
                    if self.paused:
                        logger.info(f"Rotation paused while displaying {name}")
                        while self.paused:
                            await asyncio.sleep(0.5)
                        logger.info(f"Rotation resumed, continuing with {name}")
                    await asyncio.sleep(1)
                    elapsed += 1

                # Move to next URL
                current_index = (current_index + 1) % len(urls)

        except KeyboardInterrupt:
            logger.info("Received interrupt signal, shutting down...")
        except Exception as e:
            logger.error(f"Error in rotation loop: {e}")
        finally:
            await self.cleanup()

    async def cleanup(self):
        """Clean up browser resources"""
        try:
            # Stop all background monitors
            self.running = False

            for task_name, task in [
                ('dismissal_task', self.dismissal_task),
                ('refresh_task', self.refresh_task),
                ('config_watch_task', self.config_watch_task),
            ]:
                if task:
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
                    logger.debug(f"Stopped {task_name}")

            # Close browser
            if self.browser:
                await self.browser.close()
                logger.info("Browser closed successfully")
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")

    async def run(self):
        """Main entry point"""
        logger.info("=" * 60)
        logger.info("URL Supervisor starting...")
        logger.info("=" * 60)

        await self.initialize_browser()
        await self.rotate_urls()


async def main():
    """Application entry point"""
    supervisor = URLSupervisor()
    await supervisor.run()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Application terminated by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        sys.exit(1)
