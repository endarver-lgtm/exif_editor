import io
import sys
import zipfile
from PIL import Image
from app import app
import piexif

def create_test_image(format='JPEG', with_exif=False):
    img = Image.new('RGB', (100, 100), color='red')
    out = io.BytesIO()
    
    if format == 'JPEG' and with_exif:
        exif_dict = {"0th": {}, "Exif": {}, "GPS": {}, "Interop": {}, "1st": {}, "thumbnail": None}
        exif_dict["0th"][piexif.ImageIFD.Make] = b"TestCamera"
        exif_bytes = piexif.dump(exif_dict)
        img.save(out, format=format, exif=exif_bytes)
    else:
        img.save(out, format=format)
        
    return out.getvalue()

def run_tests():
    client = app.test_client()
    
    img1 = create_test_image('JPEG', False)
    img2 = create_test_image('PNG', False)
    img3 = create_test_image('JPEG', True)
    
    data = {
        'files': [
            (io.BytesIO(img1), 'test1_noexif.jpg'),
            (io.BytesIO(img2), 'test2_png.png'),
            (io.BytesIO(img3), 'test3_withexif.jpg')
        ]
    }
    
    print("Sending POST /upload...")
    response = client.post('/upload', data=data, content_type='multipart/form-data')
    
    if response.status_code != 200:
        print(f"Failed: {response.status_code} {response.data}")
        sys.exit(1)
        
    print("Success: Received 200 OK")
    
    zip_data = io.BytesIO(response.data)
    try:
        with zipfile.ZipFile(zip_data, 'r') as zf:
            names = zf.namelist()
            print(f"ZIP contents: {names}")
            assert 'test1_noexif.jpg' in names
            assert 'test2_png.jpg' in names
            assert 'test3_withexif.jpg' in names
            
            # extract one and check EXIF
            img_data = zf.read('test1_noexif.jpg')
            img = Image.open(io.BytesIO(img_data))
            
            raw_exif = img.info.get("exif", b"")
            assert raw_exif != b""
            
            exif_dict = piexif.load(raw_exif)
            assert "GPS" in exif_dict
            assert piexif.GPSIFD.GPSLatitude in exif_dict["GPS"]
            print("EXIF GPS injected successfully!")
            print("All tests passed.")
    except Exception as e:
        print(f"ZIP validation failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    run_tests()
