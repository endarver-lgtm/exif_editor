import os
import io
import tempfile
import random
import zipfile
from flask import Flask, request, render_template, Response, stream_with_context
from PIL import Image
import piexif

app = Flask(__name__)

LOCATIONS = {
    "Brooklyn":  (40.6782, -73.9442),
    "Manhattan": (40.7831, -73.9712),
    "Queens":    (40.7282, -73.7949),
}

def to_dms(deg):
    d = int(abs(deg))
    m = int((abs(deg) - d) * 60)
    s = round(((abs(deg) - d) * 60 - m) * 60 * 100)
    return ((d, 1), (m, 1), (s, 100))

def inject_location(img_stream):
    name, (lat, lon) = random.choice(list(LOCATIONS.items()))
    lat += random.uniform(-0.005, 0.005)
    lon += random.uniform(-0.005, 0.005)
    
    img = Image.open(img_stream)
    
    if img.format != 'JPEG' or img.mode != 'RGB':
        img = img.convert('RGB')
    
    exif_dict = {"0th": {}, "Exif": {}, "GPS": {}, "Interop": {}, "1st": {}, "thumbnail": None}
    raw_exif = img.info.get("exif", b"")
    if raw_exif:
        try:
            # Check for literal b"None" or anything weird piexif can't parse
            exif_dict = piexif.load(raw_exif)
        except Exception:
            pass 
    
    for ifd in ("0th", "Exif", "GPS", "Interop", "1st"):
        if ifd not in exif_dict:
            exif_dict[ifd] = {}
            
    exif_dict["GPS"] = {
        piexif.GPSIFD.GPSLatitudeRef:  b"N" if lat >= 0 else b"S",
        piexif.GPSIFD.GPSLatitude:     to_dms(lat),
        piexif.GPSIFD.GPSLongitudeRef: b"W" if lon <= 0 else b"E",
        piexif.GPSIFD.GPSLongitude:    to_dms(abs(lon)),
    }
    exif_dict["0th"][piexif.ImageIFD.ImageDescription] = name.encode()
    
    out = io.BytesIO()
    try:
        exif_bytes = piexif.dump(exif_dict)
    except Exception:
        clean_exif_dict = {"0th": {}, "Exif": {}, "GPS": exif_dict["GPS"], "Interop": {}, "1st": {}, "thumbnail": None}
        clean_exif_dict["0th"][piexif.ImageIFD.ImageDescription] = name.encode()
        exif_bytes = piexif.dump(clean_exif_dict)
        
    img.save(out, format="JPEG", exif=exif_bytes, quality=95)
    return out.getvalue()

def generate_zip_and_cleanup(filepath):
    try:
        with open(filepath, 'rb') as f:
            while True:
                chunk = f.read(8192)
                if not chunk:
                    break
                yield chunk
    finally:
        try:
            os.remove(filepath)
        except Exception:
            pass

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload():
    files = []
    if 'files' in request.files:
        files = request.files.getlist('files')
    elif 'files[]' in request.files:
        files = request.files.getlist('files[]')
    elif 'file' in request.files:
        files = request.files.getlist('file')
        
    if not files or all(f.filename == '' for f in files):
        return "No files provided", 400

    temp_fd, temp_path = tempfile.mkstemp(suffix='.zip')
    os.close(temp_fd)
    
    try:
        with zipfile.ZipFile(temp_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for f in files:
                if f.filename == '':
                    continue
                try:
                    photo_bytes = inject_location(f.stream)
                except Exception as e:
                    print(f"Error processing {f.filename}: {e}")
                    continue
                
                filename = f.filename
                ext_index = filename.rfind('.')
                if ext_index != -1:
                    new_filename = f"{filename[:ext_index]}.jpg"
                else:
                    new_filename = f"{filename}.jpg"
                
                zf.writestr(new_filename, photo_bytes)
                
        headers = {
            'Content-Disposition': 'attachment; filename="processed_photos.zip"'
        }
        return Response(
            stream_with_context(generate_zip_and_cleanup(temp_path)),
            mimetype='application/zip',
            headers=headers
        )
    except Exception as e:
        try:
            os.remove(temp_path)
        except:
            pass
        return str(e), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)
