# 🚀 Google Colab Deployment Guide

**Deploy Cuda Qurani Backend with FREE GPU + Permanent URL!**

---

## 🎯 What You Get

✅ **100% FREE** (no credit card required)
✅ **GPU Acceleration** (Tesla T4, 16GB VRAM)
✅ **Permanent URL** (never changes!)
✅ **PC can be OFF** (backend runs in Google cloud)
✅ **Minimal Maintenance** (5 min/week restart)

**Your Production URL:**
```
wss://obconical-erminia-gloveless.ngrok-free.dev/ws/recite
```

---

## 📋 Prerequisites

### 1. Google Account
- Free Gmail/Google account
- Access to Google Colab (colab.research.google.com)

### 2. ngrok Account (FREE)
- Sign up at: https://dashboard.ngrok.com/signup
- No credit card required
- Free tier includes 1 static domain

### 3. Your Static Domain
✅ **Already claimed:** `obconical-erminia-gloveless.ngrok-free.dev`

---

## 🚀 Quick Start (15 Minutes)

### Step 1: Get ngrok Authtoken (2 min)

1. **Login to ngrok:**
   - Go to: https://dashboard.ngrok.com
   
2. **Copy your authtoken:**
   - Go to: https://dashboard.ngrok.com/get-started/your-authtoken
   - Click "Copy" button
   - Keep this token safe (you'll need it in Step 3)

---

### Step 2: Upload Backend to Colab (5 min)

1. **Open Google Colab:**
   - Go to: https://colab.research.google.com
   
2. **Upload the notebook:**
   - File → Upload notebook
   - Select: `Cuda_Qurani_Backend_Colab.ipynb`
   - Or use this link: [Open in Colab](https://colab.research.google.com)

3. **Enable GPU:**
   - Runtime → Change runtime type
   - Hardware accelerator → **GPU** (T4)
   - Click Save

4. **Upload backend code:**
   - Click folder icon (📁) on left sidebar
   - Upload entire `backend_cuda_qurani` folder
   - Or use Google Drive mount (see Alternative Upload below)

---

### Step 3: Configure & Run (5 min)

1. **Set your ngrok token:**
   - Find Cell 4 in the notebook
   - Replace `YOUR_NGROK_TOKEN` with your actual token
   ```python
   NGROK_TOKEN = "your_actual_token_here"
   ```

2. **Run all cells:**
   - Click: Runtime → Run all
   - Or press: Ctrl+F9 (Windows) / Cmd+F9 (Mac)

3. **Wait for setup:**
   - Cell 1: Installing dependencies (~3 min)
   - Cell 2: Verify GPU
   - Cell 3: Check backend code
   - Cell 4: Setup ngrok tunnel
   - Cell 5: Start backend (~2 min for first model download)

4. **Check success:**
   - Cell 4 should show: ✅ ngrok tunnel established!
   - Cell 5 should show: Uvicorn running on http://0.0.0.0:8000
   - Your backend is LIVE! 🎉

---

### Step 4: Test Your Backend (3 min)

1. **Test API Docs:**
   - Open: https://obconical-erminia-gloveless.ngrok-free.dev/docs
   - You should see FastAPI Swagger UI
   - Click "Try it out" on any endpoint

2. **Test WebSocket:**
   - Use Flutter app (already configured!)
   - Or use WebSocket test tool: https://www.websocket.org/echo.html
   - Connect to: `wss://obconical-erminia-gloveless.ngrok-free.dev/ws/recite`

3. **Check logs:**
   - Watch Cell 5 output for incoming connections
   - You should see WebSocket connection messages

---

## 📱 Flutter App Setup

### ✅ Already Configured!

Your Flutter app is already set to use the Colab backend:

**File:** `cuda_qurani/lib/config/app_config.dart`
```dart
static const String websocketUrl = 
    'wss://obconical-erminia-gloveless.ngrok-free.dev/ws/recite';
```

### To Use Local Backend (Development):

1. Comment production URL:
   ```dart
   // static const String websocketUrl = 
   //     'wss://obconical-erminia-gloveless.ngrok-free.dev/ws/recite';
   ```

2. Uncomment local URL:
   ```dart
   static const String websocketUrl = 'ws://192.168.100.90:8000/ws/recite';
   ```

3. Rebuild Flutter:
   ```bash
   flutter run
   ```

---

## 🔄 Weekly Maintenance (5 Minutes)

### Why Restart?
- Google Colab sessions timeout after ~12 hours idle
- Free tier fair use: restart once/week is normal

### How to Restart:

1. **Open your Colab notebook**
   - Go to: https://colab.research.google.com
   - Open: Cuda_Qurani_Backend_Colab.ipynb

2. **Restart & run all:**
   - Runtime → Restart and run all
   - Or: Runtime → Disconnect and delete runtime → Run all

3. **Wait 5 minutes:**
   - Dependencies reinstall
   - Backend starts
   - ngrok reconnects

4. **Verify:**
   - Check Cell 4: ✅ ngrok tunnel established
   - Check Cell 5: Uvicorn running
   - Test: https://obconical-erminia-gloveless.ngrok-free.dev/docs

5. **Done!**
   - URL is the same (no Flutter changes needed!)
   - Backend is live again

### 📅 Recommended Schedule:
```
Every Sunday morning:
├─ 9:00 AM: Open Colab
├─ 9:01 AM: Click "Restart and run all"
├─ 9:05 AM: Verify backend is running
└─ 9:06 AM: Test Flutter app (optional)

Total time: 5-6 minutes
```

---

## 🎓 Alternative Upload Methods

### Method 1: Direct Upload (Recommended)
```python
# Already in notebook Cell 3
# Just drag & drop backend_cuda_qurani folder to Colab files
```

### Method 2: Google Drive Mount
```python
# Add this to Cell 3:
from google.colab import drive
drive.mount('/content/drive')

# Copy backend from Drive:
!cp -r "/content/drive/MyDrive/backend_cuda_qurani" /content/

# Then run the rest of the cells
```

### Method 3: GitHub Clone
```python
# Add this to Cell 3:
!git clone https://github.com/YOUR_USERNAME/cuda-qurani.git
%cd cuda-qurani/backend_cuda_qurani

# Make sure you push your code to GitHub first!
```

---

## 🔧 Troubleshooting

### ❌ Error: "No GPU detected"

**Solution:**
1. Runtime → Change runtime type
2. Hardware accelerator → **GPU** (not None or TPU)
3. Save
4. Runtime → Restart and run all

---

### ❌ Error: "ngrok authentication failed"

**Solution:**
1. Check your ngrok token is correct
2. Get new token: https://dashboard.ngrok.com/get-started/your-authtoken
3. Make sure there are no extra spaces
4. Example of correct token: `2fF8x...` (long alphanumeric string)

---

### ❌ Error: "hostname already taken"

**Solution:**
1. Kill existing ngrok tunnels:
   ```python
   from pyngrok import ngrok
   ngrok.kill()
   ```
2. Check no other Colab notebooks are using the same domain
3. Run Cell 4 again

---

### ❌ Error: "backend_cuda_qurani not found"

**Solution:**
1. Make sure you uploaded the entire `backend_cuda_qurani` folder
2. Check folder structure in Colab:
   ```
   /content/
   └── backend_cuda_qurani/
       ├── app/
       ├── requirements.txt
       └── ...
   ```
3. Re-upload if structure is wrong
4. Run Cell 3 again

---

### ❌ Flutter can't connect

**Solution:**
1. Verify backend is running:
   - Open: https://obconical-erminia-gloveless.ngrok-free.dev/docs
   - Should see FastAPI Swagger UI

2. Check Flutter URL is correct:
   ```dart
   // Must be wss:// (not ws://)
   'wss://obconical-erminia-gloveless.ngrok-free.dev/ws/recite'
   ```

3. Check for typos in domain name

4. Rebuild Flutter app:
   ```bash
   flutter clean
   flutter pub get
   flutter run
   ```

5. Check Colab logs (Cell 5) for connection attempts

---

### ❌ Session keeps timing out

**Solutions:**

1. **Use Keep-Alive script:**
   - Press F12 to open browser console
   - Paste this code:
   ```javascript
   function KeepAlive(){
       console.log("Keeping Colab alive...");
       document.querySelector("colab-connect-button").click();
   }
   setInterval(KeepAlive, 60000);
   ```
   - Press Enter
   - Keep browser tab open

2. **Upgrade to Colab Pro ($10/month):**
   - Longer sessions (~24 hours)
   - Better GPU availability
   - Background execution
   - Worth it for production use!

3. **Accept weekly restarts:**
   - Set calendar reminder
   - 5 minutes once/week
   - URL never changes!

---

## 💡 Pro Tips

### 1. Save Notebook to Google Drive
```
File → Save a copy in Drive
```
- Access from any device
- Never lose your setup
- Easy to share with team

### 2. Bookmark Important URLs
```
✅ Colab Notebook: https://colab.research.google.com/drive/your-notebook-id
✅ ngrok Dashboard: https://dashboard.ngrok.com
✅ Backend API Docs: https://obconical-erminia-gloveless.ngrok-free.dev/docs
✅ Backend WebSocket: wss://obconical-erminia-gloveless.ngrok-free.dev/ws/recite
```

### 3. Monitor Backend Status
- Check Cell 5 logs regularly
- Look for errors or warnings
- Monitor GPU usage in Colab (top-right corner)

### 4. Version Control
```bash
# Commit changes before deploying
git add .
git commit -m "Update backend for Colab deployment"
git push origin main
```

### 5. Set Restart Reminder
- Calendar event: Every Sunday 9:00 AM
- Phone alarm: Weekly restart
- Takes only 5 minutes!

---

## 📊 Performance Expectations

### Latency:
```
User → Flutter App → ngrok Tunnel → Colab Backend → Whisper AI
├─ Network: ~50-100ms (ngrok routing)
├─ Backend: ~1-2s (Whisper inference on T4 GPU)
└─ Total: ~1.5-2.5s (acceptable for real-time!)
```

### Compared to Local:
```
Local (your PC):
├─ Latency: 1-1.5s (RTX 3060)
└─ Cost: ~Rp 180k/month (electricity)

Colab + ngrok:
├─ Latency: 1.5-2.5s (T4 GPU)
└─ Cost: Rp 0,- (FREE!)

Trade-off: +0.5-1s latency for FREE GPU + permanent URL
```

### Capacity:
```
Free Tier Limits:
├─ Concurrent users: ~10-50 (WebSocket connections)
├─ Requests/hour: Unlimited (fair use)
├─ Session time: ~12 hours idle, 24 hours active
└─ Weekly GPU: ~15-20 hours (fair use quota)

Perfect for:
✅ Beta testing (10-100 users)
✅ Demos & presentations
✅ Personal use
✅ Small community apps

Not ideal for:
❌ Heavy production (1000+ concurrent users)
❌ 24/7 critical services
❌ High-frequency trading apps
```

---

## 🔐 Security Notes

### Your ngrok Domain:
- ✅ HTTPS/WSS encrypted (automatic)
- ✅ Public URL (anyone can access if they know it)
- ⚠️ No built-in auth (implement in backend if needed)

### Recommendations:
1. **Add authentication** if deploying to public:
   ```python
   # In your FastAPI backend
   from fastapi import Depends, HTTPException
   from fastapi.security import HTTPBearer
   
   security = HTTPBearer()
   
   async def verify_token(credentials: HTTPBearer = Depends(security)):
       if credentials.credentials != "your-secret-token":
           raise HTTPException(401)
   ```

2. **Rate limiting** for production:
   ```python
   from slowapi import Limiter
   limiter = Limiter(key_func=get_remote_address)
   
   @app.get("/api/endpoint")
   @limiter.limit("5/minute")
   async def endpoint():
       pass
   ```

3. **Monitor logs** for unusual activity

---

## 📈 Upgrade Options

### When to Upgrade?

**Stay FREE if:**
- ✅ User base < 100
- ✅ Can restart weekly (5 min)
- ✅ OK with 1.5-2.5s latency
- ✅ Testing/beta phase

**Upgrade to Colab Pro ($10/month) if:**
- Need longer sessions (24+ hours)
- Need better GPU (V100/A100)
- Need background execution
- Want priority access

**Upgrade to HF PRO ($9/month) if:**
- Need true 24/7 uptime
- Need zero maintenance
- Want professional infrastructure
- Production app ready

**Self-host if:**
- Have powerful GPU (RTX 3060+)
- PC already on 24/7
- Want full control
- Need best performance

---

## ✅ Quick Checklist

### Initial Setup (One Time):
- [ ] Create ngrok account (FREE)
- [ ] Claim static domain: `obconical-erminia-gloveless.ngrok-free.dev`
- [ ] Get ngrok authtoken
- [ ] Upload Colab notebook
- [ ] Enable GPU in Colab settings
- [ ] Upload backend code to Colab
- [ ] Set ngrok token in Cell 4
- [ ] Run all cells
- [ ] Verify backend is running
- [ ] Test API docs
- [ ] Test Flutter app connection
- [ ] Save notebook to Google Drive
- [ ] Bookmark URLs

### Weekly Maintenance (5 Minutes):
- [ ] Open Colab notebook
- [ ] Runtime → Restart and run all
- [ ] Wait for Cell 5 (backend running)
- [ ] Verify URL still works
- [ ] Test Flutter app (optional)
- [ ] Done! ✅

---

## 🎉 Success Checklist

Your deployment is successful if:

✅ Cell 2 shows: GPU detected (Tesla T4)
✅ Cell 4 shows: ngrok tunnel established
✅ Cell 5 shows: Uvicorn running on 0.0.0.0:8000
✅ https://obconical-erminia-gloveless.ngrok-free.dev/docs loads
✅ Flutter app connects successfully
✅ Audio transcription works (1-2s latency)
✅ WebSocket shows in Cell 5 logs

**Congratulations!** You have a FREE production backend with GPU! 🚀

---

## 📞 Support

### Resources:
- **ngrok Docs:** https://ngrok.com/docs
- **Colab Docs:** https://colab.research.google.com/notebooks/intro.ipynb
- **FastAPI Docs:** https://fastapi.tiangolo.com
- **Whisper Docs:** https://github.com/openai/whisper

### Common Links:
- ngrok Dashboard: https://dashboard.ngrok.com
- Colab FAQ: https://research.google.com/colaboratory/faq.html
- Your Backend: https://obconical-erminia-gloveless.ngrok-free.dev/docs

---

## 🎯 Summary

**What You Built:**
```
FREE Production Backend:
├─ Hosting: Google Colab (FREE GPU)
├─ Tunnel: ngrok static domain (FREE permanent URL)
├─ Backend: FastAPI + Whisper AI (your code)
├─ Flutter: Already configured to use Colab backend
└─ Cost: Rp 0,- / month! 🎉

Maintenance: 5 minutes per week
URL: NEVER changes
Performance: 1.5-2.5s latency (good for real-time!)
Capacity: Perfect for beta testing & small apps
```

**Achievement Unlocked:** 🏆
- ✅ FREE GPU backend deployed
- ✅ Permanent URL (no Flutter updates!)
- ✅ Production-ready architecture
- ✅ Zero monthly costs!

**Next Steps:**
1. Test with real users
2. Monitor performance
3. Set weekly restart reminder
4. Enjoy your FREE backend! 🚀

---

**Happy Coding!** 💻✨
