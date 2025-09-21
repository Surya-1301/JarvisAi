import os
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional, Tuple
try:
    import magic
    MAGIC_AVAILABLE = True
except ImportError:
    MAGIC_AVAILABLE = False
    print("Warning: python-magic not available. File type detection will be limited.")

from PIL import Image
import pytesseract
import PyPDF2
from docx import Document
from werkzeug.utils import secure_filename
import json

# File processing configuration
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {
    'images': {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'tiff', 'webp'},
    'documents': {'pdf', 'txt', 'docx', 'doc'},
    'text': {'txt', 'md', 'py', 'js', 'html', 'css', 'json', 'xml', 'csv'}
}
MAX_FILE_SIZE = 16 * 1024 * 1024  # 16MB
MAX_CONTENT_LENGTH = 500000  # Maximum characters to extract

class FileProcessor:
    def __init__(self, upload_folder: str = UPLOAD_FOLDER):
        self.upload_folder = upload_folder
        self.ensure_upload_directory()
        
    def ensure_upload_directory(self):
        """Create upload directory if it doesn't exist"""
        if not os.path.exists(self.upload_folder):
            os.makedirs(self.upload_folder)
        
        # Create subdirectories for different file types
        for subdir in ['images', 'documents', 'text']:
            subdir_path = os.path.join(self.upload_folder, subdir)
            if not os.path.exists(subdir_path):
                os.makedirs(subdir_path)
    
    def allowed_file(self, filename: str) -> Tuple[bool, str]:
        """Check if file is allowed and return file category"""
        if '.' not in filename:
            return False, ''
        
        extension = filename.rsplit('.', 1)[1].lower()
        
        for category, extensions in ALLOWED_EXTENSIONS.items():
            if extension in extensions:
                return True, category
        
        return False, ''
    
    def get_file_info(self, file_path: str) -> Dict:
        """Get file metadata including type, size, etc."""
        try:
            stat = os.stat(file_path)
            
            # Try to get MIME type using python-magic if available
            mime_type = "application/octet-stream"  # default
            if MAGIC_AVAILABLE:
                try:
                    mime_type = magic.from_file(file_path, mime=True)
                except Exception as e:
                    print(f"Error getting MIME type with magic: {e}")
                    # Fallback to extension-based detection
                    ext = file_path.lower().split('.')[-1]
                    mime_map = {
                        'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
                        'gif': 'image/gif', 'pdf': 'application/pdf', 'txt': 'text/plain',
                        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
                    }
                    mime_type = mime_map.get(ext, "application/octet-stream")
            
            return {
                'size': stat.st_size,
                'mime_type': mime_type,
                'created_at': datetime.fromtimestamp(stat.st_ctime),
                'modified_at': datetime.fromtimestamp(stat.st_mtime)
            }
        except Exception as e:
            print(f"Error getting file info: {e}")
            return {}
    
    def extract_text_from_image(self, image_path: str) -> str:
        """Extract text from image using OCR"""
        try:
            # Open and process image
            image = Image.open(image_path)
            
            # Convert to RGB if necessary
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Extract text using pytesseract
            extracted_text = pytesseract.image_to_string(image)
            
            return extracted_text.strip()
        except Exception as e:
            print(f"Error extracting text from image: {e}")
            return ""
    
    def extract_text_from_pdf(self, pdf_path: str) -> str:
        """Extract text from PDF file"""
        try:
            text = ""
            with open(pdf_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                
                for page_num in range(len(pdf_reader.pages)):
                    page = pdf_reader.pages[page_num]
                    text += page.extract_text() + "\n"
            
            return text.strip()
        except Exception as e:
            print(f"Error extracting text from PDF: {e}")
            return ""
    
    def extract_text_from_docx(self, docx_path: str) -> str:
        """Extract text from DOCX file"""
        try:
            doc = Document(docx_path)
            text = ""
            
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            
            return text.strip()
        except Exception as e:
            print(f"Error extracting text from DOCX: {e}")
            return ""
    
    def extract_text_from_txt(self, txt_path: str) -> str:
        """Extract text from plain text file"""
        try:
            with open(txt_path, 'r', encoding='utf-8', errors='ignore') as file:
                content = file.read()
                return content.strip()
        except Exception as e:
            print(f"Error extracting text from TXT: {e}")
            return ""
    
    def process_file(self, file_path: str, filename: str, user_id: int) -> Dict:
        """Process uploaded file and extract content"""
        try:
            # Get file info
            file_info = self.get_file_info(file_path)
            
            # Determine file category
            is_allowed, category = self.allowed_file(filename)
            if not is_allowed:
                raise ValueError(f"File type not allowed: {filename}")
            
            # Extract text based on file type
            extracted_text = ""
            extraction_method = ""
            
            if category == 'images':
                extracted_text = self.extract_text_from_image(file_path)
                extraction_method = "OCR"
            elif category == 'documents':
                extension = filename.rsplit('.', 1)[1].lower()
                if extension == 'pdf':
                    extracted_text = self.extract_text_from_pdf(file_path)
                    extraction_method = "PDF extraction"
                elif extension in ['docx', 'doc']:
                    extracted_text = self.extract_text_from_docx(file_path)
                    extraction_method = "DOCX extraction"
            elif category == 'text':
                extracted_text = self.extract_text_from_txt(file_path)
                extraction_method = "Plain text"
            
            # Truncate if too long
            if len(extracted_text) > MAX_CONTENT_LENGTH:
                extracted_text = extracted_text[:MAX_CONTENT_LENGTH] + "... [truncated]"
            
            # Prepare result
            result = {
                'filename': filename,
                'category': category,
                'file_path': file_path,
                'extracted_text': extracted_text,
                'extraction_method': extraction_method,
                'file_info': file_info,
                'user_id': user_id,
                'processed_at': datetime.now()
            }
            
            return result
            
        except Exception as e:
            print(f"Error processing file: {e}")
            raise

class FileDatabase:
    def __init__(self, db_path: str = "jarvis.db"):
        self.db_path = db_path
        self.init_tables()
    
    def init_tables(self):
        """Initialize database tables for file storage"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Create uploaded_files table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS uploaded_files (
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
                )
            ''')
            
            # Create search index for extracted text
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_extracted_text 
                ON uploaded_files(extracted_text)
            ''')
            
            # Create index for user files
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_user_files 
                ON uploaded_files(user_id, uploaded_at)
            ''')
            
            conn.commit()
            
        except Exception as e:
            print(f"Error initializing file database: {e}")
        finally:
            conn.close()
    
    def save_file_record(self, file_data: Dict) -> int:
        """Save file record to database"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO uploaded_files 
                (user_id, filename, original_filename, file_path, category, 
                 file_size, mime_type, extracted_text, extraction_method)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                file_data['user_id'],
                file_data['filename'],
                file_data['filename'],  # original_filename
                file_data['file_path'],
                file_data['category'],
                file_data['file_info'].get('size', 0),
                file_data['file_info'].get('mime_type', ''),
                file_data['extracted_text'],
                file_data['extraction_method']
            ))
            
            file_id = cursor.lastrowid
            conn.commit()
            return file_id
            
        except Exception as e:
            print(f"Error saving file record: {e}")
            raise
        finally:
            conn.close()
    
    def search_files(self, query: str, user_id: int = None, limit: int = 50) -> List[Dict]:
        """Search through uploaded files and their extracted content"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Build search query
            search_query = f"%{query}%"
            sql = '''
                SELECT id, filename, category, file_size, extracted_text, 
                       extraction_method, uploaded_at
                FROM uploaded_files 
                WHERE (extracted_text LIKE ? OR filename LIKE ?)
            '''
            params = [search_query, search_query]
            
            if user_id:
                sql += ' AND user_id = ?'
                params.append(user_id)
            
            sql += ' ORDER BY uploaded_at DESC LIMIT ?'
            params.append(limit)
            
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            
            results = []
            for row in rows:
                # Extract relevant snippet from content
                content = row[4] if row[4] else ""
                snippet = self._extract_snippet(content, query)
                
                results.append({
                    'id': row[0],
                    'filename': row[1],
                    'category': row[2],
                    'file_size': row[3],
                    'snippet': snippet,
                    'extraction_method': row[5],
                    'uploaded_at': row[6]
                })
            
            return results
            
        except Exception as e:
            print(f"Error searching files: {e}")
            return []
        finally:
            conn.close()
    
    def _extract_snippet(self, content: str, query: str, context_length: int = 150) -> str:
        """Extract relevant snippet from content around search query"""
        if not content or not query:
            return content[:context_length] + "..." if len(content) > context_length else content
        
        query_lower = query.lower()
        content_lower = content.lower()
        
        # Find query position
        pos = content_lower.find(query_lower)
        if pos == -1:
            return content[:context_length] + "..." if len(content) > context_length else content
        
        # Extract context around query
        start = max(0, pos - context_length // 2)
        end = min(len(content), pos + len(query) + context_length // 2)
        
        snippet = content[start:end]
        if start > 0:
            snippet = "..." + snippet
        if end < len(content):
            snippet = snippet + "..."
        
        return snippet
    
    def get_user_files(self, user_id: int, limit: int = 100) -> List[Dict]:
        """Get all files uploaded by a user"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT id, filename, category, file_size, mime_type,
                       extraction_method, uploaded_at
                FROM uploaded_files 
                WHERE user_id = ?
                ORDER BY uploaded_at DESC
                LIMIT ?
            ''', (user_id, limit))
            
            rows = cursor.fetchall()
            
            results = []
            for row in rows:
                results.append({
                    'id': row[0],
                    'filename': row[1],
                    'category': row[2],
                    'file_size': row[3],
                    'mime_type': row[4],
                    'extraction_method': row[5],
                    'uploaded_at': row[6]
                })
            
            return results
            
        except Exception as e:
            print(f"Error getting user files: {e}")
            return []
        finally:
            conn.close()
    
    def delete_file(self, file_id: int, user_id: int = None) -> bool:
        """Delete file record and physical file"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Get file path first
            sql = 'SELECT file_path FROM uploaded_files WHERE id = ?'
            params = [file_id]
            
            if user_id:
                sql += ' AND user_id = ?'
                params.append(user_id)
            
            cursor.execute(sql, params)
            row = cursor.fetchone()
            
            if not row:
                return False
            
            file_path = row[0]
            
            # Delete from database
            cursor.execute('DELETE FROM uploaded_files WHERE id = ?', (file_id,))
            conn.commit()
            
            # Delete physical file
            if os.path.exists(file_path):
                os.remove(file_path)
            
            return True
            
        except Exception as e:
            print(f"Error deleting file: {e}")
            return False
        finally:
            conn.close()