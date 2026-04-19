import cv2
import face_recognition
import numpy as np

def get_face_encoding(image_bytes):
    """
    Accepts image bytes (JPEG/PNG) and returns 128-d face encoding.
    Returns None if no face or multiple faces detected.
    """
    # Convert bytes to numpy array
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    
    if img is None:
        return None
    
    # Convert BGR (OpenCV) to RGB (face_recognition)
    rgb_img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    
    # Detect face locations
    face_locations = face_recognition.face_locations(rgb_img)
    
    # Exactly one face required
    if len(face_locations) != 1:
        return None
    
    # Get encoding for the detected face
    encodings = face_recognition.face_encodings(rgb_img, face_locations)
    if len(encodings) == 0:
        return None
    
    return encodings[0]

def verify_face(known_encodings, unknown_encoding, tolerance=0.45):
    """
    Compare unknown encoding with list of known encodings.
    Returns (match_found, index_of_match)
    """
    if unknown_encoding is None or len(known_encodings) == 0:
        return False, None
    
    matches = face_recognition.compare_faces(known_encodings, unknown_encoding, tolerance)
    
    if True in matches:
        idx = matches.index(True)
        return True, idx
    
    return False, None

def test_face_utils():
    """Simple test function - remove later"""
    print("Face utils loaded successfully!")
    print("OpenCV version:", cv2.__version__)
    print("face_recognition version:", face_recognition.__version__)


def verify_face(known_encodings, unknown_encoding, tolerance=0.45):
    if unknown_encoding is None or len(known_encodings) == 0:
        return False, None
    
    # Calculate distances
    distances = face_recognition.face_distance(known_encodings, unknown_encoding)
    print(f"Distances to known faces: {distances}")
    
    matches = [dist <= tolerance for dist in distances]
    if True in matches:
        idx = matches.index(True)
        print(f"Match found at index {idx} with distance {distances[idx]}")
        return True, idx
    return False, None