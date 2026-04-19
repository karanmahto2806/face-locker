import os
import sys
import site

# Try to find where face_recognition_models is installed
import face_recognition_models
models_path = os.path.dirname(face_recognition_models.__file__)
print("Models path:", models_path)

# Set environment variable
os.environ['FACE_RECOGNITION_MODELS_PATH'] = models_path

# Now try importing face_recognition
import face_recognition
print("face_recognition imported successfully")
print("Version:", face_recognition.__version__)