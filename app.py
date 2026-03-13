"""
OpenBudget.uz Backend Server
Flask API for Telegram Web App
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
import logging
import os
from dotenv import load_dotenv

# .env faylni yuklash
load_dotenv()

# Flask app
app = Flask(__name__)
CORS(app)  # CORS ni yoqish (Telegram Web App uchun)

# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# OpenBudget.uz API
BASE_URL = "https://openbudget.uz"
INITIATIVE_ID = "79eff3b1-de82-48ac-8c46-d4f7875f1e0c"
BOARD_ID = "53"
VOTING_URL = f"{BASE_URL}/boards/initiatives/initiative/{BOARD_ID}/{INITIATIVE_ID}"
API_CAPTCHA_ENDPOINT = f"{BASE_URL}/api/v2/vote/mvc/captcha"
API_VERIFY_ENDPOINT = f"{BASE_URL}/api/v2/vote/mvc/verify"


@app.route('/api/get-captcha', methods=['GET'])
def get_captcha():
    """
    Captcha rasmlarini olish
    """
    try:
        # OpenBudget.uz dan captcha rasmlarini olish
        response = requests.get(VOTING_URL, timeout=10)
        
        if response.status_code == 200:
            # HTML ni parse qilib captcha rasmlarini topish
            html = response.text
            
            # A va B rasmlarni topish (base64 format)
            import re
            
            # Rasm A
            match_a = re.search(r'<img[^>]*src="(data:image/png;base64,[^"]+)"[^>]*alt=""', html)
            # Rasm B  
            match_b = re.search(r'<img[^>]*id="imageB"[^>]*src="(data:image/png;base64,[^"]+)"', html)
            
            if match_a and match_b:
                return jsonify({
                    'success': True,
                    'imageA': match_a.group(1),
                    'imageB': match_b.group(1)
                })
            else:
                logger.error("Captcha rasmlari topilmadi")
                return jsonify({
                    'success': False,
                    'message': 'Captcha rasmlari topilmadi'
                }), 404
        else:
            return jsonify({
                'success': False,
                'message': f'Server xatosi: {response.status_code}'
            }), 500
            
    except Exception as e:
        logger.error(f"Captcha olishda xatolik: {e}")
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500


@app.route('/api/send-sms', methods=['POST'])
def send_sms():
    """
    SMS kod yuborish
    """
    try:
        data = request.json
        phone = data.get('phone')
        points = data.get('points')
        
        if not phone or not points:
            return jsonify({
                'success': False,
                'message': 'Telefon raqam va captcha nuqtalari kerak'
            }), 400
        
        # Telefon raqamni format qilish
        phone_formatted = phone.replace('+998', '').replace(' ', '').replace('-', '')
        phone_formatted = f"{phone_formatted[:2]} {phone_formatted[2:5]}-{phone_formatted[5:7]}-{phone_formatted[7:]}"
        
        # Captcha nuqtalarini format qilish
        points_formatted = [{"id": str(p['id']), "x": p['x'], "y": p['y']} for p in points]
        
        # OpenBudget.uz API ga yuborish
        payload = {
            'phoneNumber': phone_formatted,
            'points': points_formatted
        }
        
        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        logger.info(f"Sending SMS to {phone_formatted}")
        logger.info(f"Payload: {payload}")
        
        response = requests.post(
            API_CAPTCHA_ENDPOINT,
            data=payload,
            headers=headers,
            timeout=10
        )
        
        logger.info(f"Response status: {response.status_code}")
        logger.info(f"Response text: {response.text[:500]}")
        
        if response.status_code == 200:
            # Javobni tahlil qilish
            text = response.text.lower()
            
            if 'sms' in text and 'yuborildi' in text:
                return jsonify({
                    'success': True,
                    'message': 'SMS kod yuborildi'
                })
            elif 'аввал' in text or 'мувафф' in text:
                return jsonify({
                    'success': False,
                    'message': 'Bu raqam orqali allaqachon ovoz berilgan'
                })
            else:
                return jsonify({
                    'success': False,
                    'message': response.text
                })
        else:
            return jsonify({
                'success': False,
                'message': f'Server xatosi: {response.status_code}'
            }), 500
            
    except Exception as e:
        logger.error(f"SMS yuborishda xatolik: {e}")
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500


@app.route('/api/verify-sms', methods=['POST'])
def verify_sms():
    """
    SMS kodni tekshirish
    """
    try:
        data = request.json
        phone = data.get('phone')
        code = data.get('code')
        
        if not phone or not code:
            return jsonify({
                'success': False,
                'message': 'Telefon raqam va SMS kod kerak'
            }), 400
        
        # Telefon raqamni format qilish
        phone_clean = phone.replace('+998', '').replace(' ', '').replace('-', '')
        
        # Turli formatlarni sinab ko'rish
        phone_formats = [
            phone,  # +998901234567
            '998' + phone_clean,  # 998901234567
            phone_clean,  # 901234567
            f"{phone_clean[:2]} {phone_clean[2:5]}-{phone_clean[5:7]}-{phone_clean[7:]}"  # 90 123-45-67
        ]
        
        for phone_format in phone_formats:
            logger.info(f"Trying verify with phone: {phone_format}")
            
            # GET request
            try:
                params = {
                    'phone': phone_format,
                    'code': code,
                    'initiative_id': INITIATIVE_ID
                }
                
                response = requests.get(
                    API_VERIFY_ENDPOINT,
                    params=params,
                    headers={'User-Agent': 'Mozilla/5.0'},
                    timeout=10
                )
                
                logger.info(f"Verify response [{response.status_code}]: {response.text[:500]}")
                
                if response.status_code == 200:
                    try:
                        json_response = response.json()
                        if json_response.get('success') or json_response.get('status') == 'success':
                            return jsonify({
                                'success': True,
                                'message': 'Ovozingiz qabul qilindi!'
                            })
                    except:
                        text = response.text.lower()
                        if 'muvaffaqiyatli' in text or 'success' in text:
                            return jsonify({
                                'success': True,
                                'message': 'Ovozingiz qabul qilindi!'
                            })
            except Exception as e:
                logger.error(f"GET verify failed: {e}")
            
            # POST request
            try:
                payload = {
                    'phone': phone_format,
                    'code': code,
                    'initiative_id': INITIATIVE_ID,
                    'board_id': BOARD_ID
                }
                
                response = requests.post(
                    API_VERIFY_ENDPOINT,
                    json=payload,
                    headers={
                        'Content-Type': 'application/json',
                        'User-Agent': 'Mozilla/5.0'
                    },
                    timeout=10
                )
                
                logger.info(f"Verify POST response [{response.status_code}]: {response.text[:500]}")
                
                if response.status_code == 200:
                    try:
                        json_response = response.json()
                        if json_response.get('success') or json_response.get('status') == 'success':
                            return jsonify({
                                'success': True,
                                'message': 'Ovozingiz qabul qilindi!'
                            })
                    except:
                        text = response.text.lower()
                        if 'muvaffaqiyatli' in text or 'success' in text:
                            return jsonify({
                                'success': True,
                                'message': 'Ovozingiz qabul qilindi!'
                            })
            except Exception as e:
                logger.error(f"POST verify failed: {e}")
        
        return jsonify({
            'success': False,
            'message': 'SMS kod noto\'g\'ri yoki muddati o\'tgan'
        }), 400
        
    except Exception as e:
        logger.error(f"SMS verify xatolik: {e}")
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500


@app.route('/health', methods=['GET'])
def health():
    """Health check"""
    return jsonify({'status': 'ok'})


if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
