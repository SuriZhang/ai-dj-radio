import os
import shutil

def create_directory_structure():
    # Main directories
    directories = [
        'backend/api',
        'backend/core',
        'backend/models',
        'backend/tasks',
        'backend/utils',
        'data/raw',
        'data/tts',
        'data/mixed',
        'data/video',
        'prompts',
        'scripts',
        'docker'
    ]
    
    # Create directories
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
        print(f"Created directory: {directory}")
    
    # Create empty __init__.py files in Python packages
    python_packages = [
        'backend',
        'backend/api',
        'backend/core',
        'backend/models',
        'backend/tasks',
        'backend/utils'
    ]
    
    for package in python_packages:
        init_file = os.path.join(package, '__init__.py')
        if not os.path.exists(init_file):
            with open(init_file, 'w') as f:
                pass
            print(f"Created: {init_file}")

if __name__ == "__main__":
    create_directory_structure() 