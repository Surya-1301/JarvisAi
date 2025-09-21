#!/bin/bash

# File Upload Features Setup Script
# This script installs the system dependencies required for file processing

echo "🚀 Setting up Jarvis File Upload Features..."
echo

# Detect OS
if [[ "$OSTYPE" == "darwin"* ]]; then
    # macOS
    echo "📱 Detected macOS"
    echo "Installing dependencies with Homebrew..."
    
    # Check if Homebrew is installed
    if ! command -v brew &> /dev/null; then
        echo "❌ Homebrew not found. Please install Homebrew first:"
        echo "   /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
        exit 1
    fi
    
    # Install tesseract for OCR
    echo "Installing Tesseract OCR..."
    brew install tesseract
    
    # Install additional language packs (optional)
    echo "Installing additional language support..."
    brew install tesseract-lang
    
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    # Linux
    echo "🐧 Detected Linux"
    
    # Check if apt is available (Debian/Ubuntu)
    if command -v apt-get &> /dev/null; then
        echo "Installing dependencies with apt..."
        
        # Update package list
        sudo apt-get update
        
        # Install tesseract and language packs
        sudo apt-get install -y tesseract-ocr tesseract-ocr-eng
        
        # Install additional useful language packs
        sudo apt-get install -y tesseract-ocr-spa tesseract-ocr-fra tesseract-ocr-deu
        
    # Check if yum is available (RedHat/CentOS/Fedora)
    elif command -v yum &> /dev/null; then
        echo "Installing dependencies with yum..."
        
        # Install EPEL repository first (if needed)
        sudo yum install -y epel-release
        
        # Install tesseract
        sudo yum install -y tesseract tesseract-langpack-eng
        
    # Check if dnf is available (newer Fedora)
    elif command -v dnf &> /dev/null; then
        echo "Installing dependencies with dnf..."
        
        # Install tesseract
        sudo dnf install -y tesseract tesseract-langpack-eng
        
    else
        echo "❌ Could not detect package manager. Please install manually:"
        echo "   - tesseract-ocr"
        echo "   - tesseract language packs"
        exit 1
    fi
    
else
    echo "❌ Unsupported operating system: $OSTYPE"
    echo "Please install Tesseract OCR manually for your system."
    exit 1
fi

echo
echo "✅ System dependencies installed successfully!"
echo

# Verify installation
echo "🔍 Verifying installation..."
if command -v tesseract &> /dev/null; then
    echo "✅ Tesseract OCR: $(tesseract --version | head -n1)"
else
    echo "❌ Tesseract OCR not found in PATH"
    echo "Please check your installation and restart your terminal."
    exit 1
fi

echo
echo "📦 Next steps:"
echo "1. Install Python dependencies:"
echo "   pip install -r requirements.txt"
echo
echo "2. Run the application:"
echo "   python app.py"
echo
echo "3. Access the file upload features in the chat interface"
echo
echo "🎉 Setup complete! Your Jarvis assistant now supports file uploads with text extraction."