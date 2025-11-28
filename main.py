#!/usr/bin/env python3
"""
URL Supervisor - Display multiple URLs in rotation
A simple yet efficient app for supervising applications by displaying
web pages from different monitoring tools.
"""

import asyncio
import logging
import sys
import time
from pathlib import Path
from typing import List, Dict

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

                try:
                    page = await self.context.new_page()
                    await page.goto(url, timeout=30000, wait_until='domcontentloaded')
                    self.pages.append(page)
                    logger.info(f"Loaded: {name} - {url}")
                except Exception as e:
                    logger.error(f"Failed to load {name} ({url}): {e}")
                    # Create page anyway to maintain tab order
                    page = await self.context.new_page()
                    self.pages.append(page)

            logger.info("Browser initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize browser: {e}")
            sys.exit(1)

    async def rotate_urls(self):
        """Main rotation loop - display each URL for configured duration"""
        urls = self.config.get('urls', [])
        default_duration = self.config.get('default_duration', 30)

        logger.info(f"Starting URL rotation with {len(urls)} URLs")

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
