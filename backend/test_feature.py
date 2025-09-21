import time
from feature import CopilotChat, hotword
import threading

def test_copilot_chat():
    print("\nTesting Copilot Chat...")
    try:
        # Uses environment variables GITHUB_TOKEN and COPILOT_MODEL
        # Get your token from: https://github.com/settings/tokens (need GitHub Models access)
        chat = CopilotChat()
        
        # Test a simple message
        response = chat.chat("Hello, this is a test message.")
        print("Copilot Response:", response)
        print("Copilot Chat Test: PASSED\n")
    except Exception as e:
        print("Copilot Chat Test: FAILED")
        print(f"Error: {e}\n")

def test_hotword():
    print("Testing Hotword Detection...")
    print("Say 'jarvis' or 'alexa' to test...")
    print("Press Ctrl+C to stop the test")
    
    try:
        hotword()
    except KeyboardInterrupt:
        print("\nHotword Test: STOPPED by user")
    except Exception as e:
        print("Hotword Test: FAILED")
        print(f"Error: {e}")

if __name__ == "__main__":
    print("Starting Feature Tests...")
    
    # Test Copilot Chat in a separate thread
    chat_thread = threading.Thread(target=test_copilot_chat)
    chat_thread.start()
    chat_thread.join()
    
    # Test Hotword Detection
    test_hotword()