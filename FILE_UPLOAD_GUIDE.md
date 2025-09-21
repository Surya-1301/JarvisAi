# File Upload & Processing Features

## Overview

Jarvis now supports comprehensive file upload and processing capabilities with text extraction and search functionality. Users can upload images, documents, and text files, and the system will automatically extract text content using OCR and document parsing technologies.

## Supported File Types

### Images (OCR Processing)
- **Extensions**: `.png`, `.jpg`, `.jpeg`, `.gif`, `.bmp`, `.tiff`, `.webp`
- **Processing**: Uses Tesseract OCR to extract text from images
- **Use Cases**: Screenshots, scanned documents, photos with text

### Documents
- **PDF**: `.pdf` - Extracts text using PyPDF2
- **Word Documents**: `.docx`, `.doc` - Extracts text using python-docx
- **Use Cases**: Reports, articles, contracts, presentations

### Text Files
- **Extensions**: `.txt`, `.md`, `.py`, `.js`, `.html`, `.css`, `.json`, `.xml`, `.csv`
- **Processing**: Direct text content reading
- **Use Cases**: Code files, configuration files, data files

## Features

### 1. File Upload
- **Drag & Drop**: Simply drag files onto the upload area
- **Click to Browse**: Click the upload area to select files
- **Real-time Validation**: Instant feedback on file type and size
- **Progress Tracking**: Visual feedback during upload and processing
- **Size Limit**: 16MB maximum file size

### 2. Text Extraction
- **OCR for Images**: Automatic text recognition from images
- **Document Parsing**: Structured text extraction from PDFs and Word docs
- **Metadata Extraction**: File size, type, upload time tracking
- **Content Preview**: Shows extracted text preview after upload

### 3. Search Functionality
- **Full-Text Search**: Search through all extracted content
- **Filename Search**: Find files by name
- **Smart Snippets**: Shows relevant text snippets around search terms
- **Real-time Results**: Instant search results as you type

### 4. File Management
- **My Files**: View all your uploaded files
- **File Details**: See file metadata and extraction information
- **Delete Files**: Remove files you no longer need
- **Admin Panel**: Comprehensive file management for administrators

## Usage Guide

### For Users

#### Uploading Files
1. **Navigate to Chat Interface**: Log in and go to the chat page
2. **Upload Section**: Find the file upload area at the top
3. **Select File**: Either drag & drop or click to browse for files
4. **Upload**: Click "Upload & Process" button
5. **Processing**: Wait for text extraction to complete
6. **Preview**: Review the extracted text content

#### Searching Files
1. **Search Box**: Use the search input in the upload section
2. **Enter Query**: Type keywords or phrases to search for
3. **View Results**: Browse through matching files and snippets
4. **File Management**: Use "My Files" to see all your uploads

#### Using Extracted Content
- **Chat Integration**: Extracted text can be referenced in conversations
- **Content Preview**: View snippets of extracted text
- **Download Reference**: Use search results to find specific information

### For Administrators

#### File Management Dashboard
1. **Admin Panel**: Access via `/admin/files`
2. **Statistics**: View total files, storage usage, and user activity
3. **Search & Filter**: Search all files with advanced filters
4. **Content Review**: View extracted content from any file
5. **File Management**: Delete files and manage storage

#### Monitoring
- **User Activity**: Track file uploads by user
- **Storage Usage**: Monitor total storage consumption
- **Content Oversight**: Review extracted content for compliance

## Technical Implementation

### Backend Components

#### File Processor (`backend/file_processor.py`)
- **FileProcessor Class**: Handles file validation and text extraction
- **FileDatabase Class**: Manages database operations for file metadata
- **OCR Integration**: Uses pytesseract for image text extraction
- **Document Parsing**: PyPDF2 and python-docx for document processing

#### API Endpoints
- `POST /upload`: Upload and process files
- `GET /search-files`: Search through uploaded content
- `GET /my-files`: List user's files
- `DELETE /delete-file/<id>`: Delete specific files
- `GET /admin/files`: Admin file management (API)
- `GET /admin/file-content/<id>`: View file content (Admin)

### Frontend Components

#### Upload Interface
- **Drag & Drop Zone**: Intuitive file selection
- **Progress Indicators**: Real-time upload status
- **File Validation**: Client-side type and size checking
- **Status Messages**: Clear feedback for all operations

#### Search Interface
- **Search Input**: Real-time search capabilities
- **Results Display**: Formatted search results with snippets
- **File Listing**: Comprehensive file management interface

### Database Schema

#### uploaded_files Table
```sql
CREATE TABLE uploaded_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    file_path TEXT NOT NULL,
    category TEXT NOT NULL,
    file_size INTEGER,
    mime_type TEXT,
    extracted_text TEXT,
    extraction_method TEXT,
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id)
);
```

## Security Features

### File Validation
- **Type Checking**: Only allowed file types accepted
- **Size Limits**: 16MB maximum to prevent abuse
- **Secure Filenames**: Uses secure_filename() for safe storage
- **Magic Number Validation**: Uses python-magic for actual file type detection

### Access Control
- **User Isolation**: Users can only access their own files
- **Admin Privileges**: Administrators can view and manage all files
- **Session Management**: Requires login for all file operations
- **Path Security**: Prevents directory traversal attacks

### Data Protection
- **Unique Filenames**: UUID-based naming prevents conflicts
- **Organized Storage**: Files stored in categorized subdirectories
- **Database Indexing**: Efficient search with proper indexing
- **Content Truncation**: Large content truncated to prevent memory issues

## Installation Requirements

### System Dependencies
```bash
# OCR Support (required for image processing)
sudo apt-get install tesseract-ocr
sudo apt-get install tesseract-ocr-eng  # English language pack

# For macOS
brew install tesseract
```

### Python Dependencies
All required packages are included in `requirements.txt`:
- `Pillow==10.0.0` - Image processing
- `pytesseract==0.3.10` - OCR functionality
- `python-magic==0.4.27` - File type detection
- `PyPDF2==3.0.1` - PDF text extraction
- `python-docx==0.8.11` - Word document processing
- `werkzeug==3.0.1` - Secure file handling

### Configuration

#### Environment Variables
```bash
# Optional: Custom upload folder
UPLOAD_FOLDER=uploads

# Optional: Custom database path
DB_PATH=jarvis.db
```

#### File Limits
- **Max File Size**: 16MB (configurable in Flask config)
- **Max Content Length**: 500,000 characters per file
- **Supported Extensions**: See file type lists above

## Troubleshooting

### Common Issues

#### OCR Not Working
- **Issue**: Images uploaded but no text extracted
- **Solution**: Install tesseract-ocr system package
- **macOS**: `brew install tesseract`
- **Ubuntu**: `sudo apt-get install tesseract-ocr`

#### File Upload Fails
- **Issue**: Files rejected during upload
- **Check**: File type in allowed extensions list
- **Check**: File size under 16MB limit
- **Check**: Proper file permissions in upload directory

#### Search Not Finding Content
- **Issue**: Search returns no results for known content
- **Check**: Text extraction completed successfully
- **Check**: Search terms match extracted content
- **Verify**: Database contains extracted text

#### Permission Errors
- **Issue**: Cannot create upload directories
- **Solution**: Ensure write permissions for upload folder
- **Command**: `chmod 755 uploads/`

### Performance Considerations

#### Large Files
- Text extraction may take time for large files
- Consider implementing background processing for very large files
- Monitor disk space usage with many uploads

#### OCR Processing
- OCR is CPU-intensive for large images
- Consider image preprocessing for better OCR results
- Implement rate limiting for heavy OCR usage

## Future Enhancements

### Planned Features
1. **Background Processing**: Async text extraction for large files
2. **Advanced OCR**: Support for multiple languages and better accuracy
3. **File Versioning**: Track multiple versions of the same file
4. **Bulk Operations**: Upload and process multiple files at once
5. **Export Functions**: Export search results and file lists
6. **API Integration**: RESTful API for external integrations

### Possible Integrations
- **Cloud Storage**: S3, Google Drive, Dropbox integration
- **Advanced Search**: Elasticsearch for better search capabilities
- **AI Analysis**: Content categorization and summarization
- **Collaboration**: File sharing between users
- **Webhooks**: Real-time notifications for file processing

## Support

For issues related to file upload and processing features:

1. **Check Logs**: Monitor console output for error messages
2. **Verify Dependencies**: Ensure all required packages are installed
3. **Test Configuration**: Verify upload directory permissions
4. **Contact Admin**: Report persistent issues to system administrator