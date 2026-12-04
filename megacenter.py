import requests
from config import MEGA_USER, MEGA_KEY

API_URL = "https://megatec-center.com"

def send_request(payload):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json"
    }
    try:
        response = requests.post(
            API_URL,
            auth=(MEGA_USER.strip(), MEGA_KEY.strip()),
            data=payload,
            headers=headers,
            timeout=25
        )
        if not response.text.strip():
            return {"status": False, "message": "السيرفر أعاد رداً فارغاً، تأكد من تفعيل الـ IP."}
        
        data = response.json()
        code = data.get("code")
        if code == 401:
            data["message"] = "اسم المستخدم أو مفتاح API غير صحيح."
        elif code == 405:
            data["message"] = "رصيدك الأساسي في ميجا سنتر غير كافٍ."
        elif code == 417:
            data["message"] = "عنوان الـ IP غير مصرح به في حسابك بميجا سنتر."
        return data
    except Exception as e:
        return {"status": False, "message": f"خطأ في الاتصال: {str(e)}"}

def get_balance():
    return send_request({"request": "balance"})

def get_services():
    return send_request({"request": "servicelist"})

def place_order(service_id, reference_id, player_id):
    return send_request({
        "request": "neworder",
        "service": str(service_id).strip(),
        "reference": str(reference_id).strip(),
        "player_id": str(player_id).strip()
    })

def check_order_status(order_id):
    return send_request({
        "request": "orderstatus",
        "id": str(order_id).strip()
    })
