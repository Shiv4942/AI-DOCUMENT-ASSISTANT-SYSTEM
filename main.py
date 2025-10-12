import os #interact with environment variables(OS)
import gc #garbage collection
import time #time-related functions
import tempfile #create temporary files
import shutil #high-level file operations
import requests #HTTP requests
from typing import List, Dict, Any, Optional, Union   #type hints
from contextlib import asynccontextmanager  #manage async context
import asyncio #asynchronous programming
import functools #higher-order functions
from pathlib import Path #object-oriented filesystem paths
import mimetypes #file type detection

from fastapi import FastAPI, HTTPException, Depends, status, UploadFile, File, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from pydantic import BaseModel #data validation and settings management
from dotenv import load_dotenv

from langchain_pinecone import PineconeVectorStore
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import PyPDFLoader, Docx2txtLoader
from langchain.chains import RetrievalQA #chain for retrieval-based QA , Question answering over vector DB.
from langchain.prompts import PromptTemplate
from langchain_groq import ChatGroq
from pinecone import Pinecone, ServerlessSpec

from fastapi.middleware.cors import CORSMiddleware
# Additional imports for different file types
try:
    from PIL import Image
    import pytesseract
    OCRE_AVAILABLE = True
except ImportError:
    OCRE_AVAILABLE = False
    print("Warning: PIL/pytesseract not available. Image processing disabled.")

try:
    import docx2txt
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False
    print("Warning: docx2txt not available. Word document processing disabled.")

load_dotenv()




# =============================================================================
# MEMORY MANAGEMENT UTILITIES
# =============================================================================

class MemoryManager:
    """Memory management for low-memory environments"""
    
    def __init__(self):
        self.cleanup_threshold = 400  # MB
    
    def force_cleanup(self):
        """Aggressive memory cleanup"""
        for _ in range(3):
            gc.collect()
    
    def get_memory_usage(self):
        """Get current memory usage in MB"""
        try:
            import psutil
            process = psutil.Process()
            return process.memory_info().rss / 1024 / 1024
        except ImportError:
            return 0  # psutil not available
    
    def check_and_cleanup(self):
        """Check memory and cleanup if needed"""
        memory_mb = self.get_memory_usage()
        if memory_mb > self.cleanup_threshold:
            print(f"Memory high: {memory_mb:.1f}MB - cleaning up")
            self.force_cleanup()

# Global memory manager
memory_manager = MemoryManager()

def memory_cleanup_decorator(func):
    """Decorator to ensure memory cleanup after function execution"""
    
    if asyncio.iscoroutinefunction(func):
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            try:
                result = await func(*args, **kwargs)
                return result
            finally:
                memory_manager.check_and_cleanup()
        return async_wrapper
    else:
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                memory_manager.check_and_cleanup()
        return sync_wrapper


security = HTTPBearer()
# =============================================================================
# FASTAPI APP WITH MEMORY MANAGEMENT AUTHORIZATION
def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Verify Bearer token"""
    token = credentials.credentials
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing token",
            headers={"WWW-Authenticate": "Bearer"}
        )
    return token
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app lifecycle with memory optimization"""
    global index, embedding_model
    try:
        print("Initializing services with memory optimization...")
        pc, index = initialize_pinecone()
        embedding_model = initialize_embeddings_lazy()
        print("Services initialized successfully")
        memory_manager.force_cleanup()
    except Exception as e:
        print(f"Failed to initialize services: {e}")
    
    yield
    
    cleanup_globals()
    memory_manager.force_cleanup()
    print("App shutdown - memory cleaned")

app = FastAPI(
    title="Enhanced RAG API with Text Generation & Translation", 
    version="3.0.0",
    lifespan=lifespan
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # or ["*"] for development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
security = HTTPBearer()

# =============================================================================
# PYDANTIC MODELS
# =============================================================================

class HackRXRequest(BaseModel):
    documents: str
    questions: List[str]

class HackRXResponse(BaseModel):
    answers: List[str]

class FileUploadResponse(BaseModel):
    filename: str
    file_type: str
    chunks_processed: int
    message: str

class QuestionRequest(BaseModel):
    questions: List[str]

# NEW MODELS FOR TEXT GENERATION AND TRANSLATION
class TextGenerationRequest(BaseModel):
    prompt: str
    max_tokens: Optional[int] = 512
    temperature: Optional[float] = 0.7
    use_document_context: Optional[bool] = True

class TextGenerationResponse(BaseModel):
    generated_text: str
    prompt: str
    tokens_used: Optional[int] = None

class SummarizationRequest(BaseModel):
    text: Optional[str] = None  # Direct text to summarize
    use_document: Optional[bool] = True  # Use uploaded document
    summary_type: Optional[str] = "comprehensive"  # comprehensive, brief, key_points
    max_tokens: Optional[int] = 300

class SummarizationResponse(BaseModel):
    summary: str
    summary_type: str
    source: str  # "document" or "provided_text"
    word_count: int

class TranslationRequest(BaseModel):
    text: str
    target_language: str
    source_language: Optional[str] = "auto"  # auto-detect or specify

class TranslationResponse(BaseModel):
    translated_text: str
    source_language: str
    target_language: str
    original_text: str

# =============================================================================
# GLOBAL VARIABLES
# =============================================================================

vectorstore = None
index = None
embedding_model = None
_embedding_model_loaded = False
current_document_info = None  # Store info about currently processed document
document_full_text = None  # Store full text of document for summarization

def cleanup_globals():
    """Clean up global variables"""
    global vectorstore, index, embedding_model, _embedding_model_loaded, current_document_info, document_full_text
    vectorstore = None
    index = None
    embedding_model = None
    _embedding_model_loaded = False
    current_document_info = None
    document_full_text = None
    gc.collect()

# =============================================================================
# INITIALIZATION FUNCTIONS
# =============================================================================

def initialize_pinecone():
    """Initialize Pinecone with minimal memory footprint"""
    pinecone_api_key = os.getenv("PINECONE_API_KEY")
    if not pinecone_api_key:
        raise ValueError("Missing Pinecone API key")
    
    pc = Pinecone(api_key=pinecone_api_key)
    index_name = "retrieval"
    
    if index_name not in pc.list_indexes().names():
        pc.create_index(
            name=index_name,
            dimension=1024,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1")
        )
        time.sleep(10)
    
    return pc, pc.Index(index_name)

def initialize_embeddings_lazy():
    return None

def get_embedding_model():
    """Get embedding model with lazy initialization"""
    global embedding_model, _embedding_model_loaded
    
    if not _embedding_model_loaded:
        print("Loading embedding model (one-time initialization)...")
        embedding_model = HuggingFaceEmbeddings(
            model_name="BAAI/bge-large-en-v1.5",
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
            cache_folder=os.getenv("HF_HOME", "/tmp/huggingface")
        )
        _embedding_model_loaded = True
        memory_manager.force_cleanup()
        print("Embedding model loaded")
    
    return embedding_model

def get_llm_model(temperature: float = 0.1, max_tokens: int = 512):
    """Get LLM model for text generation"""
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise HTTPException(status_code=500, detail="GROQ API key not configured")
    
    return ChatGroq(
        model_name="llama-3.3-70b-versatile",
        groq_api_key=groq_api_key,
        temperature=temperature,
        max_tokens=max_tokens,
    )

# =============================================================================
# FILE PROCESSING FUNCTIONS
# =============================================================================

def get_file_type(filename: str, content_type: str = None) -> str:
    """Determine file type from filename and content type"""
    ext = Path(filename).suffix.lower()
    
    if ext in ['.pdf']:
        return 'pdf'
    elif ext in ['.doc', '.docx']:
        return 'word'
    elif ext in ['.png', '.jpg', '.jpeg', '.tiff', '.bmp', '.gif']:
        return 'image'
    elif ext in ['.txt']:
        return 'text'
    else:
        # Try to guess from content type
        if content_type:
            if 'pdf' in content_type:
                return 'pdf'
            elif 'word' in content_type or 'document' in content_type:
                return 'word'
            elif 'image' in content_type:
                return 'image'
            elif 'text' in content_type:
                return 'text'
    
    return 'unknown'

def process_pdf_file(file_path: str) -> tuple[List, str]:
    """Process PDF file and extract text chunks + full text"""
    loader = PyPDFLoader(file_path)
    documents = []
    full_text_parts = []
    
    for page in loader.lazy_load():
        documents.append(page)
        full_text_parts.append(page.page_content)
    
    full_text = "\n\n".join(full_text_parts)
    return documents, full_text

def process_word_file(file_path: str) -> tuple[List, str]:
    """Process Word document and extract text"""
    if not DOCX_AVAILABLE:
        raise HTTPException(status_code=400, detail="Word document processing not available")
    
    try:
        text = docx2txt.process(file_path)
        
        if not text.strip():
            raise Exception("No text extracted")
        
        from langchain.schema import Document
        doc = Document(
            page_content=text,
            metadata={"source": file_path, "type": "word"}
        )
        return [doc], text
        
    except Exception as e:
        print(f"Error processing Word file: {e}")
        raise HTTPException(status_code=400, detail=f"Error processing Word file: {str(e)}")

def process_image_file(file_path: str) -> tuple[List, str]:
    """Process image file using OCR"""
    if not OCRE_AVAILABLE:
        raise HTTPException(status_code=400, detail="Image processing not available. Install PIL and pytesseract.")
    
    try:
        image = Image.open(file_path)
        text = pytesseract.image_to_string(image)
        
        if not text.strip():
            raise Exception("No text found in image")
        
        from langchain.schema import Document
        doc = Document(
            page_content=text,
            metadata={"source": file_path, "type": "image"}
        )
        return [doc], text
        
    except Exception as e:
        print(f"Error processing image file: {e}")
        raise HTTPException(status_code=400, detail=f"Error processing image file: {str(e)}")

def process_text_file(file_path: str) -> tuple[List, str]:
    """Process plain text file"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            text = f.read()
        
        from langchain.schema import Document
        doc = Document(
            page_content=text,
            metadata={"source": file_path, "type": "text"}
        )
        return [doc], text
        
    except Exception as e:
        print(f"Error processing text file: {e}")
        raise HTTPException(status_code=400, detail=f"Error processing text file: {str(e)}")

def process_uploaded_file(file_path: str, file_type: str, filename: str):
    """Process uploaded file based on type"""
    global vectorstore, index, current_document_info, document_full_text
    
    try:
        # Clear existing vectors
        clear_index()
        
        # Get embedding model
        embedding_model = get_embedding_model()
        
        # Initialize fresh vectorstore
        vectorstore = PineconeVectorStore(index=index, embedding=embedding_model)
        
        # Process file based on type
        if file_type == 'pdf':
            documents, full_text = process_pdf_file(file_path)
        elif file_type == 'word':
            documents, full_text = process_word_file(file_path)
        elif file_type == 'image':
            documents, full_text = process_image_file(file_path)
        elif file_type == 'text':
            documents, full_text = process_text_file(file_path)
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {file_type}")
        
        # Store full text for summarization
        document_full_text = full_text
        
        # Update metadata
        for doc in documents:
            doc.metadata.update({
                "filename": filename,
                "processed_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "file_type": file_type
            })
        
        # Split documents into chunks
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=800,
            chunk_overlap=80,
            separators=["\n\n", "\n", ". ", ", ", " ", ""]
        )
        
        all_chunks = []
        batch_size = 15
        
        for doc in documents:
            chunks = text_splitter.split_documents([doc])
            all_chunks.extend(chunks)
            
            # Process in batches
            if len(all_chunks) >= batch_size:
                vectorstore.add_documents(all_chunks[:batch_size])
                print(f"Added batch of {batch_size} chunks")
                del all_chunks[:batch_size]
                memory_manager.force_cleanup()
        
        # Process remaining chunks
        if all_chunks:
            vectorstore.add_documents(all_chunks)
            total_chunks = len(all_chunks)
        else:
            total_chunks = len(documents) * 3  # Estimate
        
        # Store document info
        current_document_info = {
            "filename": filename,
            "file_type": file_type,
            "chunks": total_chunks,
            "processed_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "word_count": len(full_text.split()) if full_text else 0
        }
        
        print(f"File processed: {filename} ({file_type}), {total_chunks} chunks")
        
        # Cleanup
        del all_chunks, documents
        memory_manager.force_cleanup()
        
        return total_chunks
        
    except Exception as e:
        print(f"Error processing uploaded file: {e}")
        raise

# =============================================================================
# NEW TEXT PROCESSING FUNCTIONS
# =============================================================================

def generate_text(prompt: str, temperature: float = 0.7, max_tokens: int = 512, use_context: bool = True) -> str:
    """Generate text using LLM with optional document context"""
    try:
        llm = get_llm_model(temperature=temperature, max_tokens=max_tokens)
        
        if use_context and vectorstore:
            # Use retrieval for context
            retriever = vectorstore.as_retriever(search_kwargs={"k": 3})
            relevant_docs = retriever.get_relevant_documents(prompt)
            
            if relevant_docs:
                context = "\n\n".join([doc.page_content for doc in relevant_docs])
                enhanced_prompt = f"""Context from document:
{context}

Based on the above context and your knowledge, {prompt}"""
            else:
                enhanced_prompt = prompt
        else:
            enhanced_prompt = prompt
        
        # Generate response
        response = llm.invoke(enhanced_prompt)
        result = response.content if hasattr(response, 'content') else str(response)
        
        del llm
        memory_manager.force_cleanup()
        
        return result
        
    except Exception as e:
        error_msg = f"Error generating text: {str(e)}"
        print(error_msg)
        memory_manager.force_cleanup()
        return error_msg

def summarize_text(text: str = None, summary_type: str = "comprehensive", max_tokens: int = 300) -> str:
    """Summarize text with different summary types"""
    try:
        # Determine what to summarize
        if text:
            content_to_summarize = text
            source = "provided_text"
        elif document_full_text:
            content_to_summarize = document_full_text
            source = "document"
        else:
            return "No text available to summarize"
        
        # Truncate if too long (keep first part to avoid token limits)
        if len(content_to_summarize) > 8000:
            content_to_summarize = content_to_summarize[:8000] + "..."
        
        # Create prompt based on summary type
        if summary_type == "brief":
            prompt = f"""Provide a brief summary in 2-3 sentences of the following text:

{content_to_summarize}

Brief Summary:"""
        elif summary_type == "key_points":
            prompt = f"""Extract and list the key points from the following text:

{content_to_summarize}

Key Points:"""
        else:  # comprehensive
            prompt = f"""Provide a comprehensive summary of the following text, covering all main topics and important details:

{content_to_summarize}

Comprehensive Summary:"""
        
        llm = get_llm_model(temperature=0.3, max_tokens=max_tokens)
        response = llm.invoke(prompt)
        summary = response.content if hasattr(response, 'content') else str(response)
        
        del llm
        memory_manager.force_cleanup()
        
        return summary
        
    except Exception as e:
        error_msg = f"Error summarizing text: {str(e)}"
        print(error_msg)
        raise HTTPException(status_code=500, detail=error_msg)

@app.post("/translate", response_model=TranslationResponse)
@memory_cleanup_decorator
async def translate_text_endpoint(
    request: TranslationRequest,
    token: str = Depends(verify_token)
):
    """Translate text to target language"""
    
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty")
    
    if len(request.text) > 5000:
        raise HTTPException(status_code=400, detail="Text too long (max 5000 characters)")
    
    if not request.target_language.strip():
        raise HTTPException(status_code=400, detail="Target language is required")
    
    try:
        translated_text, detected_source = translate_text(
            text=request.text,
            target_language=request.target_language,
            source_language=request.source_language
        )
        
        return TranslationResponse(
            translated_text=translated_text,
            source_language=detected_source,
            target_language=request.target_language,
            original_text=request.text
        )
        
    except Exception as e:
        error_msg = f"Error translating text: {str(e)}"
        print(error_msg)
        raise HTTPException(status_code=500, detail=error_msg)

# =============================================================================
# FILE UPLOAD ENDPOINTS
# =============================================================================

@app.post("/upload-file", response_model=FileUploadResponse)
@memory_cleanup_decorator
async def upload_file(
    file: UploadFile = File(...),
    token: str = Depends(verify_token)
):
    """Upload and process a file (PDF, Word, Image, or Text)"""
    
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
    
    # Check file size (limit to 50MB)
    file_size = 0
    temp_file_path = None
    
    try:
        # Get file type
        file_type = get_file_type(file.filename, file.content_type)
        
        if file_type == 'unknown':
            raise HTTPException(
                status_code=400, 
                detail=f"Unsupported file type. Supported: PDF, Word (DOCX), Images (PNG/JPG/etc), Text"
            )
        
        # Create temporary file
        suffix = Path(file.filename).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            temp_file_path = temp_file.name
            
            # Write file content
            while True:
                chunk = await file.read(8192)  # Read in chunks
                if not chunk:
                    break
                file_size += len(chunk)
                
                # Check file size limit (50MB)
                if file_size > 50 * 1024 * 1024:
                    raise HTTPException(status_code=400, detail="File size exceeds 50MB limit")
                
                temp_file.write(chunk)
        
        print(f"Processing uploaded file: {file.filename} ({file_type})")
        
        # Process the file
        chunks_processed = process_uploaded_file(temp_file_path, file_type, file.filename)
        
        return FileUploadResponse(
            filename=file.filename,
            file_type=file_type,
            chunks_processed=chunks_processed,
            message=f"File processed successfully. You can now ask questions, generate text, or summarize it."
        )
        
    except HTTPException:
        raise
    except Exception as e:
        error_msg = f"Error processing file: {str(e)}"
        print(error_msg)
        raise HTTPException(status_code=500, detail=error_msg)
    finally:
        # Clean up temporary file
        if temp_file_path and os.path.exists(temp_file_path):
            try:
                os.unlink(temp_file_path)
            except Exception:
                pass

@app.post("/ask-questions")
@memory_cleanup_decorator
async def ask_questions(
    request: QuestionRequest,
    token: str = Depends(verify_token)
):
    """Ask questions about the currently processed document"""
    
    if not vectorstore:
        raise HTTPException(
            status_code=400, 
            detail="No document processed. Please upload a file first using /upload-file endpoint."
        )
    
    if not request.questions or len(request.questions) == 0:
        raise HTTPException(status_code=400, detail="At least one question is required")
    
    if len(request.questions) > 10:
        raise HTTPException(status_code=400, detail="Maximum 10 questions allowed")
    
    try:
        answers = []
        
        for i, question in enumerate(request.questions):
            if question.strip():
                print(f"Processing question {i+1}/{len(request.questions)}: {question[:50]}...")
                answer = process_single_question_optimized(question.strip())
                answers.append(answer)
                memory_manager.force_cleanup()
            else:
                answers.append("Empty question provided")
        
        return {
            "answers": answers,
            "document_info": current_document_info,
            "questions_processed": len(answers)
        }
        
    except Exception as e:
        error_msg = f"Error processing questions: {str(e)}"
        print(error_msg)
        raise HTTPException(status_code=500, detail=error_msg)



# =============================================================================
# STATUS AND UTILITY ENDPOINTS
# =============================================================================

@app.get("/current-document")
def get_current_document_info():
    """Get information about currently processed document"""
    if not current_document_info:
        return {"message": "No document currently processed"}
    
    return {
        "document_info": current_document_info,
        "vectorstore_active": vectorstore is not None,
        "ready_for_questions": vectorstore is not None,
        "ready_for_summarization": document_full_text is not None,
        "document_available": document_full_text is not None
    }

@app.get("/memory-status")
def get_memory_status():
    """Get detailed memory status"""
    memory_mb = memory_manager.get_memory_usage()
    
    return {
        "memory_usage_mb": f"{memory_mb:.1f}",
        "memory_threshold_mb": memory_manager.cleanup_threshold,
        "embedding_model_loaded": _embedding_model_loaded,
        "vectorstore_active": vectorstore is not None,
        "python_objects": len(gc.get_objects()),
        "gc_counts": gc.get_count(),
        "current_document": current_document_info,
        "document_text_available": document_full_text is not None
    }

@app.post("/clear/")
def clear_vectorstore():
    """Clear vectorstore with memory cleanup"""
    try:
        clear_index()
        global vectorstore, current_document_info, document_full_text
        vectorstore = None
        current_document_info = None
        document_full_text = None
        memory_manager.force_cleanup()
        return {"message": "Vector store and document text cleared successfully"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.get("/supported-formats")
def get_supported_formats():
    """Get list of supported file formats"""
    formats = {
        "pdf": {
            "extensions": [".pdf"],
            "description": "PDF documents",
            "available": True
        },
        "word": {
            "extensions": [".doc", ".docx"],
            "description": "Microsoft Word documents", 
            "available": DOCX_AVAILABLE
        },
        "images": {
            "extensions": [".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".gif"],
            "description": "Images (OCR extraction)",
            "available": OCRE_AVAILABLE
        },
        "text": {
            "extensions": [".txt"],
            "description": "Plain text files",
            "available": True
        }
    }
    
    return {
        "supported_formats": formats,
        "max_file_size_mb": 50,
        "max_questions_per_request": 10,
        "features": {
            "document_qa": "Ask questions about uploaded documents",
            "text_generation": "Generate text with optional document context",
            "summarization": "Summarize documents or provided text",
            "translation": "Translate text between languages"
        }
    }

@app.get("/supported-languages")
def get_supported_languages():
    """Get list of supported languages for translation"""
    languages = {
        "es": "Spanish",
        "fr": "French", 
        "de": "German",
        "it": "Italian",
        "pt": "Portuguese",
        "ru": "Russian",
        "ja": "Japanese",
        "ko": "Korean",
        "zh": "Chinese",
        "ar": "Arabic",
        "hi": "Hindi",
        "tr": "Turkish",
        "nl": "Dutch",
        "sv": "Swedish",
        "da": "Danish",
        "no": "Norwegian",
        "pl": "Polish",
        "cs": "Czech",
        "fi": "Finnish",
        "hu": "Hungarian"
    }
    
    return {
        "supported_languages": languages,
        "note": "You can use language codes (e.g., 'es') or full names (e.g., 'Spanish')",
        "auto_detection": "Set source_language to 'auto' for automatic detection"
    }

# =============================================================================
# EXAMPLE USAGE ENDPOINT
# =============================================================================

@app.get("/examples")
def get_usage_examples():
    """Get usage examples for all endpoints"""
    return {
        "examples": {
            "file_upload": {
                "endpoint": "POST /upload-file",
                "description": "Upload a document for processing",
                "curl_example": """curl -X POST "https://your-api.com/upload-file" \\
  -H "Authorization: Bearer YOUR_TOKEN" \\
  -F "file=@document.pdf\""""
            },
            "ask_questions": {
                "endpoint": "POST /ask-questions",
                "description": "Ask questions about uploaded document",
                "example_payload": {
                    "questions": [
                        "What is the main topic of this document?",
                        "Can you extract the key statistics mentioned?"
                    ]
                }
            },
            "text_generation": {
                "endpoint": "POST /generate-text",
                "description": "Generate text with optional document context",
                "example_payload": {
                    "prompt": "Based on the document, write a brief introduction about the topic",
                    "temperature": 0.7,
                    "max_tokens": 300,
                    "use_document_context": True
                }
            },
            "summarization": {
                "endpoint": "POST /summarize",
                "description": "Summarize document or provided text",
                "example_payload": {
                    "use_document": True,
                    "summary_type": "comprehensive",
                    "max_tokens": 300
                }
            },
            "translation": {
                "endpoint": "POST /translate",
                "description": "Translate text between languages",
                "example_payload": {
                    "text": "Hello, how are you?",
                    "target_language": "es",
                    "source_language": "auto"
                }
            }
        },
        "workflow": [
            "1. Upload a document using /upload-file",
            "2. Ask questions using /ask-questions",
            "3. Generate related text using /generate-text",
            "4. Summarize the document using /summarize",
            "5. Translate content using /translate"
        ]
    }

# =============================================================================
# STARTUP
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 10000))
    uvicorn.run(
        "main:app", 
        host="0.0.0.0", 
        port=port,
        workers=1,
        loop="asyncio",
        log_level="info",
        access_log=True,
        timeout_keep_alive=5,
        limit_concurrency=50
    )

def translate_text(text: str, target_language: str, source_language: str = "auto") -> tuple[str, str]:
    """Translate text using LLM"""
    try:
        # Language mapping for common languages
        language_map = {
            "es": "Spanish", "fr": "French", "de": "German", "it": "Italian",
            "pt": "Portuguese", "ru": "Russian", "ja": "Japanese", "ko": "Korean",
            "zh": "Chinese", "ar": "Arabic", "hi": "Hindi", "tr": "Turkish",
            "nl": "Dutch", "sv": "Swedish", "da": "Danish", "no": "Norwegian",
            "pl": "Polish", "cs": "Czech", "fi": "Finnish", "hu": "Hungarian"
        }
        
        target_lang_name = language_map.get(target_language.lower(), target_language)
        
        if source_language == "auto":
            prompt = f"""Translate the following text to {target_lang_name}. If the source language is not obvious, first identify it then translate:

Text to translate: {text}

Translation:"""
            detected_source = "auto-detected"
        else:
            source_lang_name = language_map.get(source_language.lower(), source_language)
            prompt = f"""Translate the following text from {source_lang_name} to {target_lang_name}:

Text to translate: {text}

Translation:"""
            detected_source = source_language
        
        llm = get_llm_model(temperature=0.1, max_tokens=512)
        response = llm.invoke(prompt)
        translation = response.content if hasattr(response, 'content') else str(response)
        
        del llm
        memory_manager.force_cleanup()
        
        return translation, detected_source
        
    except Exception as e:
        error_msg = f"Error translating text: {str(e)}"
        print(error_msg)
        memory_manager.force_cleanup()
        return error_msg, source_language

# =============================================================================
# EXISTING CORE FUNCTIONS (unchanged)
# =============================================================================

def clear_index():
    """Clear index with memory cleanup"""
    global index, document_full_text
    try:
        if index:
            index.delete(delete_all=True)
            print("Cleared all existing vectors from index")
            time.sleep(2)
            document_full_text = None
            memory_manager.force_cleanup()
    except Exception as e:
        print(f"Warning: Could not clear index: {e}")

def download_pdf_streaming(url: str) -> str:
    """Download PDF with streaming to minimize memory usage"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        print(f"Downloading PDF from: {url}")
        
        with requests.get(url, headers=headers, timeout=60, stream=True) as response:
            response.raise_for_status()
            
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        tmp_file.write(chunk)
                
                print(f"PDF downloaded to: {tmp_file.name}")
                return tmp_file.name
                
    except Exception as e:
        print(f"Failed to download PDF: {e}")
        raise HTTPException(status_code=400, detail=f"Failed to download PDF: {str(e)}")

def process_pdf_memory_optimized(pdf_url: str):
    """Process PDF from URL with aggressive memory optimization"""
    global vectorstore, index, current_document_info, document_full_text
    
    pdf_path = None
    try:
        pdf_path = download_pdf_streaming(pdf_url)
        clear_index()
        
        embedding_model = get_embedding_model()
        vectorstore = PineconeVectorStore(index=index, embedding=embedding_model)
        
        loader = PyPDFLoader(pdf_path)
        all_chunks = []
        full_text_parts = []
        batch_size = 5
        page_count = 0
        
        for page in loader.lazy_load():
            page.metadata.update({
                "source_url": pdf_url,
                "processed_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "page_number": page_count
            })
            
            full_text_parts.append(page.page_content)
            
            text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=800,
                chunk_overlap=80,
                separators=["\n\n", "\n", ". ", ", ", " ", ""]
            )
            
            page_chunks = text_splitter.split_documents([page])
            all_chunks.extend(page_chunks)
            page_count += 1
            
            if len(all_chunks) >= batch_size * 3:
                vectorstore.add_documents(all_chunks[:batch_size * 3])
                print(f"Added batch of {batch_size * 3} chunks (page {page_count})")
                del all_chunks[:batch_size * 3]
                memory_manager.force_cleanup()
        
        # Store full text
        document_full_text = "\n\n".join(full_text_parts)
        
        if all_chunks:
            vectorstore.add_documents(all_chunks)
            total_chunks = len(all_chunks)
        else:
            total_chunks = page_count * 3
            
        current_document_info = {
            "source_url": pdf_url,
            "file_type": "pdf",
            "chunks": total_chunks,
            "processed_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "word_count": len(document_full_text.split()) if document_full_text else 0
        }
        
        print(f"PDF processed: {page_count} pages, ~{total_chunks} chunks")
        del all_chunks, full_text_parts
        memory_manager.force_cleanup()
        
        return total_chunks
        
    except Exception as e:
        print(f"Error processing PDF: {e}")
        raise
    finally:
        if pdf_path and os.path.exists(pdf_path):
            try:
                os.unlink(pdf_path)
            except Exception:
                pass
        memory_manager.force_cleanup()

def process_single_question_optimized(question: str) -> str:
    """Process question with memory optimization"""
    if not vectorstore:
        return "Error: No document processed"
    
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        return "Error: GROQ API key not configured"
    
    try:
        retriever = vectorstore.as_retriever(search_kwargs={"k": 5})
        
        llm = ChatGroq(
            model_name="llama-3.3-70b-versatile",
            groq_api_key=groq_api_key,
            temperature=0.1,
            max_tokens=512,
        )
        
        prompt_template = """Answer based on the context provided. Be precise and include specific details like numbers, percentages, and conditions.

Context: {context}

Question: {question}

Answer:"""
        
        PROMPT = PromptTemplate(template=prompt_template, input_variables=["context", "question"])
        
        qa_chain = RetrievalQA.from_chain_type(
            llm=llm,
            chain_type="stuff",
            retriever=retriever,
            return_source_documents=False,
            chain_type_kwargs={"prompt": PROMPT}
        )
        
        result = qa_chain(question)
        answer = result.get("result", "No answer generated")
        
        del qa_chain, llm, retriever
        memory_manager.force_cleanup()
        
        print(f"Question processed: {question[:30]}...")
        return answer
        
    except Exception as e:
        error_msg = f"Error processing question: {str(e)}"
        print(f"{error_msg}")
        memory_manager.force_cleanup()
        return error_msg

# =============================================================================
# API ENDPOINTS
# =============================================================================

@app.api_route("/", methods=["GET", "POST", "HEAD", "OPTIONS"])
def read_root():
    return {
        "message": "Enhanced RAG API with Text Generation & Translation", 
        "status": "healthy",
        "features": ["Document Processing", "Q&A", "Text Generation", "Summarization", "Translation"]
    }

@app.api_route("/health", methods=["GET", "POST", "HEAD", "OPTIONS"])
def health_check():
    memory_mb = memory_manager.get_memory_usage()
    return {
        "status": "healthy", 
        "service": "Enhanced RAG API", 
        "memory_mb": f"{memory_mb:.1f}",
        "memory_optimized": True,
        "supported_formats": ["PDF", "Word (DOCX)", "Images (PNG, JPG, etc.)", "Text"],
        "features": ["Document Q&A", "Text Generation", "Summarization", "Translation"],
        "ocr_available": OCRE_AVAILABLE,
        "docx_available": DOCX_AVAILABLE
    }

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Verify Bearer token"""
    token = credentials.credentials
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing token",
            headers={"WWW-Authenticate": "Bearer"}
        )
    return token

# =============================================================================
# NEW ENDPOINTS FOR TEXT GENERATION AND TRANSLATION
# =============================================================================

@app.post("/generate-text", response_model=TextGenerationResponse)
@memory_cleanup_decorator
async def generate_text_endpoint(
    request: TextGenerationRequest,
    token: str = Depends(verify_token)
):
    """Generate text using LLM with optional document context"""
    
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")
    
    if len(request.prompt) > 2000:
        raise HTTPException(status_code=400, detail="Prompt too long (max 2000 characters)")
    
    try:
        generated_text = generate_text(
            prompt=request.prompt,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            use_context=request.use_document_context
        )
        
        return TextGenerationResponse(
            generated_text=generated_text,
            prompt=request.prompt,
            tokens_used=len(generated_text.split())  # Rough estimate
        )
        
    except Exception as e:
        error_msg = f"Error generating text: {str(e)}"
        print(error_msg)
        raise HTTPException(status_code=500, detail=error_msg)

@app.post("/summarize", response_model=SummarizationResponse)
@memory_cleanup_decorator
async def summarize_text_endpoint(
    request: SummarizationRequest,
    token: str = Depends(verify_token)
):
    """Summarize text or uploaded document"""
    
    if request.text and len(request.text) > 10000:
        raise HTTPException(status_code=400, detail="Text too long (max 10000 characters)")
    
    if not request.text and not document_full_text:
        raise HTTPException(
            status_code=400, 
            detail="No text provided and no document uploaded. Either provide text or upload a document first."
        )
    
    try:
        summary = summarize_text(
            text=request.text if request.text else None,
            summary_type=request.summary_type,
            max_tokens=request.max_tokens
        )
        
        source = "provided_text" if request.text else "document"
        text_to_count = request.text if request.text else document_full_text
        word_count = len(text_to_count.split()) if text_to_count else 0
        
        return SummarizationResponse(
            summary=summary,
            summary_type=request.summary_type,
            source=source,
            word_count=word_count
        )
        
    except Exception as e:
        error_msg = f"Error summarizing text: {str(e)}"
        print(error_msg)
        raise HTTPException(status_code=500, detail=error_msg)
    
   