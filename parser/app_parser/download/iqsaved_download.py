import glob
import logging
import os
import random
import time

import requests
from selenium.common import TimeoutException
from selenium.webdriver.common.by import By

from app_parser.download.selenium_download import get_text_preview
from app_parser.utils.media_check import ensure_faststart, has_audio_stream
from app_parser.utils.selenium_utils import open_page

logger = logging.getLogger(__name__)


def post_iqsaved_download(driver, post_shortcode, author_url, dir_path=None):
    url = f'https://iqsaved.com/download-posts/{post_shortcode}/'
    if not iqsaved_download(driver, url, dir_path):
        return False
    files = glob.glob(os.path.join(dir_path, "*.mp4"))
    if files:
        get_text_preview(driver, author_url, post_shortcode, dir_path)
    else:
        get_text_preview(driver, author_url, post_shortcode, dir_path, False)
    time.sleep(5)
    return True
def story_iqsaved_download(driver, story_shortcode, author_name, dir_path=None):
    url = f'https://iqsaved.com/ru/download-stories/{author_name}-{story_shortcode}/'
    return iqsaved_download(driver, url, dir_path)

def iqsaved_download(driver, url, dir_path=None):
    try:
        logger.info(f'Iqsaved download {url}')
        open_page(driver, url, __name__)
        time.sleep(random.uniform(3, 6))
        driver.execute_script("window.scrollBy(0, 500);")
        time.sleep(random.uniform(1, 3))
        driver.execute_script("window.scrollBy(0, 500);")
        time.sleep(random.uniform(1, 3))
        driver.execute_script("window.scrollBy(0, 500);")
        time.sleep(random.uniform(3, 6))
        driver.execute_script("window.scrollBy(0, 500);")
        time.sleep(random.uniform(1, 3))
        driver.execute_script("window.scrollBy(0, 500);")
        time.sleep(random.uniform(1, 3))
        driver.execute_script("window.scrollBy(0, 500);")

        video_elements = driver.find_elements(By.XPATH,
                                              "//a[contains(text(), 'Download video') or contains(text(), 'Скачать видео')]")

        photo_elements = driver.find_elements(By.XPATH,
                                              "//a[contains(text(), 'Download photo') or contains(text(), 'Скачать фото')]")

        logger.debug(f"Find video: {len(video_elements)}")
        logger.debug(f"Find photo: {len(photo_elements)}")

        video_links = []
        for i, elem in enumerate(video_elements):
            try:
                link_info = elem.get_attribute('href')
                if link_info.startswith('https://iqsaved.com/'):
                    continue
                video_links.append(link_info)
            except Exception as e:
                logger.error(f"Error while getting video url {i + 1}: {e}")
                return False

        photo_links = []
        for i, elem in enumerate(photo_elements):
            try:
                link_info = elem.get_attribute('href')
                if link_info.startswith('https://iqsaved.com/'):
                    continue
                photo_links.append(link_info)
            except Exception as e:
                logger.error(f"Error while getting photo url {i + 1}: {e}")
                return False

        if not photo_links and not video_links:
            logger.warning("Iqsaved returned no media links for %s (%s)", url, dir_path)
            return False
        os.makedirs(dir_path, exist_ok=True)
        for link in photo_links:
            response = requests.get(link, stream=True, timeout=30)
            response.raise_for_status()
            file_path = os.path.join(dir_path, f"photo_{int(time.time_ns())}.jpg")
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            if not os.path.getsize(file_path):
                logger.warning("Empty Iqsaved photo: %s", file_path)
                os.remove(file_path)
                return False
            logger.info("Iqsaved photo saved: %s", file_path)
            time.sleep(5)
        for link in video_links:
            response = requests.get(link, stream=True, timeout=30)
            response.raise_for_status()
            file_path = os.path.join(dir_path, f"video_{int(time.time_ns())}.mp4")
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            logger.info(f"✅ Video saved successfully in: {file_path}")
            if not has_audio_stream(file_path):
                logger.warning(f"⚠️ Видео с iqsaved без звука, бракуем: {file_path}")
                os.remove(file_path)
                return False
            if not ensure_faststart(file_path):
                logger.warning(f"⚠️ Не удалось привести видео к faststart: {file_path}")
            time.sleep(5)
        return True
    except TimeoutException as e:
        raise e
    except Exception as e:
        logger.error(f"Error while getting post: {e}")
        return False
