"""
OCR processing module for extracting text from Ramadan timetable images.
Uses EasyOCR for text extraction with image preprocessing.
"""
import cv2
import numpy as np
from PIL import Image
import easyocr
from typing import List, Tuple, Optional
import io


class OCRProcessor:
    """Handles OCR processing of timetable images."""
    
    def __init__(self):
        """Initialize EasyOCR reader."""
        # Initialize EasyOCR with English and Uzbek support
        # You can add more languages if needed: ['en', 'uz']
        self.reader = easyocr.Reader(['en'], gpu=False)
    
    def preprocess_image(self, image_bytes: bytes) -> np.ndarray:
        """
        Preprocess image to improve OCR accuracy.
        
        Args:
            image_bytes: Raw image bytes
            
        Returns:
            Preprocessed image as numpy array
        """
        # Convert bytes to PIL Image
        image = Image.open(io.BytesIO(image_bytes))
        
        # Convert to RGB if necessary
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # Convert PIL to OpenCV format
        img_array = np.array(image)
        img_cv = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
        
        # Convert to grayscale
        gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
        
        # Apply denoising
        denoised = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)
        
        # Increase contrast using CLAHE (Contrast Limited Adaptive Histogram Equalization)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        
        # Optional: Apply thresholding for better text extraction
        # Uncomment if needed for very dark/light images
        # _, thresh = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        # return thresh
        
        return enhanced
    
    def extract_text(self, image_bytes: bytes) -> List[Tuple[str, Tuple, str]]:
        """
        Extract text from image using OCR.
        
        Args:
            image_bytes: Raw image bytes
            
        Returns:
            List of tuples: (text, bounding_box, confidence)
        """
        try:
            # Preprocess image
            processed_image = self.preprocess_image(image_bytes)
            
            # Run OCR
            results = self.reader.readtext(processed_image)
            
            # Format results: (text, bbox, confidence)
            extracted = []
            for (bbox, text, confidence) in results:
                extracted.append((text, bbox, confidence))
            
            return extracted
            
        except Exception as e:
            print(f"OCR processing error: {e}")
            return []
    
    def get_full_text(self, image_bytes: bytes) -> str:
        """
        Get all extracted text as a single string.
        
        Args:
            image_bytes: Raw image bytes
            
        Returns:
            Combined text from OCR
        """
        results = self.extract_text(image_bytes)
        text_lines = [text for text, _, _ in results]
        return '\n'.join(text_lines)
