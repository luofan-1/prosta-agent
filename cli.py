import logging
import os
import re

from dotenv import load_dotenv

from prosta import ai

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")


def extract_images(msg):
    images = []

    def take(path):
        if path.lower().endswith(IMAGE_EXTS) and os.path.isfile(path):
            images.append(path)
            return True
        return False

    def repl_quoted(m):
        return "" if take(m.group(1)) else m.group(0)

    text = re.sub(r'''["']([^"']+)["']''', repl_quoted, msg)
    parts = [token for token in text.split() if not take(token)]
    return " ".join(parts).strip(), images


def init_env():
    global api_key, base_url, model
    load_dotenv()
    api_key = os.getenv("PROSTA_API_KEY")
    base_url = os.getenv("PROSTA_BASE_URL")
    model = os.getenv("PROSTA_MODEL")
    # print(api_key, base_url, model)

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    init_env()
    ai.init_client(api_key, base_url)

    while True:
        msg = input("user> ")
        if msg==":q":
            break
        msg, images = extract_images(msg)
        resp = ai.get_response(model, "high", msg, images=images)
        print(f"assistant> {resp}\n")

if __name__=="__main__":
    main()
