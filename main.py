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
import sys
import time
from pathlib import Path
from typing import List, Dict, Any

import yaml
from playwright.async_api import async_playwright, Browser, Page, BrowserContext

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
        self.browser: Browser = None
        self.context: BrowserContext = None
        self.pages: List[Page] = []
        self.dismissal_task = None
        self.running = False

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
                except Exception as e:
                    logger.error(f"Failed to load {name} ({url}): {e}")
                    # Create page anyway to maintain tab order
                    page = await self.context.new_page()
                    self.pages.append(page)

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

    async def rotate_urls(self):
        """Main rotation loop - display each URL for configured duration"""
        urls = self.config.get('urls', [])
        default_duration = self.config.get('default_duration', 30)

        logger.info(f"Starting URL rotation with {len(urls)} URLs")

        # Start dismissal monitor in background
        self.running = True
        self.dismissal_task = asyncio.create_task(self.dismissal_monitor())

        current_index = 0

        try:
            while True:
                url_config = urls[current_index]
                url = url_config.get('url')
                name = url_config.get('name', f'Tab {current_index + 1}')
                duration = url_config.get('duration', default_duration)

                # Bring the current tab to front
                try:
                    await self.pages[current_index].bring_to_front()
                    logger.info(f"Displaying: {name} ({url}) for {duration} seconds")
                except Exception as e:
                    logger.error(f"Failed to display {name}: {e}")

                # Wait for configured duration
                await asyncio.sleep(duration)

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
            # Stop dismissal monitor
            self.running = False
            if self.dismissal_task:
                self.dismissal_task.cancel()
                try:
                    await self.dismissal_task
                except asyncio.CancelledError:
                    pass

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
