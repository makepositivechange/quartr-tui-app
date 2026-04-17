from dotenv import load_dotenv
from app.tui.ui import Transcript

_ = load_dotenv()

def main():
    Transcript().run()

if __name__ == "__main__":
    main()
