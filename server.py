import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import sqlite3
import hashlib
import uuid
import os
import json
import asyncio
import re
from collections import deque
from dotenv import load_dotenv

# --- 替换为 OpenAI 库 (用于 DeepSeek) ---
from openai import OpenAI
from memos.api.client import MemOSClient

load_dotenv()
# ================= 配置区 =================
# ⚠️ 填入你的 DeepSeek API Key
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY") #你自己的 DeepSeek API Key,要自己去申请
MEMOS_API_KEY = os.getenv("MEMOS_API_KEY")   # Memos Key (可选)
PROXY_PORT = os.getenv("PROXY_PORT") # 你的代理端口（没有翻墙就不填）
DB_FILE = "users.db"

# 3. 检查 Key 是否存在
if not DEEPSEEK_API_KEY:
    print("❌ 错误：未找到 API Key,请确保创建了 .env 文件")
    # 这里不要抛出异常，防止直接闪退看不到报错，或者你可以选择抛出异常
    
# 配置网络代理
if PROXY_PORT:
    os.environ["HTTP_PROXY"] = f"http://127.0.0.1:{PROXY_PORT}"
    os.environ["HTTPS_PROXY"] = f"http://127.0.0.1:{PROXY_PORT}"

# 初始化 DeepSeek 客户端
client = OpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

# 初始化 Memos 客户端
try:
    mem_client = MemOSClient(api_key=MEMOS_API_KEY)
    print("✅ MemOS Client Connected")
except Exception as e:
    mem_client = None
    print(f"❌ MemOS Connection Failed: {e}")

# 🧠 全局短期记忆库 (内存)
# 格式: { "username": deque([...messages...], maxlen=20) }
CHAT_HISTORY = {}

# 🌍 全局计数器，用于控制日记触发频率
USER_MSG_COUNTS = {}

# ================= 数据库逻辑 (已修改) =================

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # 尝试建表
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (username TEXT PRIMARY KEY, 
                  password_hash TEXT, 
                  memos_user_id TEXT,
                  current_conv_id TEXT,
                  favorability INTEGER DEFAULT 0)''') # <--- 确保有这一列
    
    # ⚠️ 自动迁移：防止老数据库报错
    try:
        c.execute("ALTER TABLE users ADD COLUMN favorability INTEGER DEFAULT 0")
    except Exception:
        pass # 列已存在，忽略
    
    conn.commit()
    conn.close()

def get_user(username):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE username=?", (username,))
    user = c.fetchone()
    conn.close()
    return user

def create_user(username, password):
    if get_user(username): return False
    memos_uid = f"user_{username}_{str(uuid.uuid4())[:8]}"
    default_conv_id = "conv_default"
    pwd_hash = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?)", (username, pwd_hash, memos_uid, default_conv_id, 0))
    conn.commit()
    conn.close()
    return True

def verify_user(username, password):
    user = get_user(username)
    if not user: return False
    pwd_hash = hashlib.sha256(password.encode()).hexdigest()
    return user[1] == pwd_hash

# --- 新增：好感度读写函数 ---
def get_favorability(username):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT favorability FROM users WHERE username=?", (username,))
    res = c.fetchone()
    conn.close()
    return res[0] if res is not None else 0

def update_favorability(username, new_score):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # 限制分数范围 -100 到 200
    safe_score = max(-100, min(200, int(new_score)))
    c.execute("UPDATE users SET favorability=? WHERE username=?", (safe_score, username))
    conn.commit()
    conn.close()
    return safe_score

# ================= 辅助功能：日记摘要 =================
async def summarize_and_save(username, messages_list, memos_user_id, conv_id):
    """
    后台任务：总结最近的对话并存入 Memos
    """
    if not mem_client: return
    
    print(f"📝 正在为 {username} 生成日记摘要...")
    
    # 提取文本内容
    context_text = ""
    for m in messages_list:
        role = "奈奈" if m['role'] == "assistant" else "欧尼酱"
        context_text += f"{role}: {m['content']}\n"

    prompt = f"""
    请根据以下对话记录，以“奈奈”的口吻写一篇简短的日记。
    重点记录：
    1. 欧尼酱今天教了什么或者问了什么？
    2. 你们之间的互动（是甜蜜还是吵架了）。
    3. 此时此刻的心情。
    字数控制在 100 字以内。
    
    对话记录：
    {context_text}
    """
    
    try:
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": prompt}],
            stream=False
        )
        summary = response.choices[0].message.content
        
        # 存入 Memos，带上特殊的 Tag 方便区分
        mem_client.add_message(
            messages=[{"role": "assistant", "content": f"【📅 奈奈的日记】\n{summary}"}],
            user_id=memos_user_id,
            conversation_id=conv_id
        )
        print(f"✅ 日记已保存: {summary[:20]}...")
    except Exception as e:
        print(f"❌ 日记生成失败: {e}")

# ================= FastAPI 应用定义 =================
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class AuthRequest(BaseModel):
    username: str
    password: str

class ChatRequest(BaseModel):
    message: str
    userId: str

class GreetRequest(BaseModel):
    userId: str

# ================= 接口路由 =================

@app.post("/api/register")
async def register(req: AuthRequest):
    if create_user(req.username, req.password):
        return {"success": True, "message": "Account created"}
    return {"success": False, "message": "Username already exists"}

@app.post("/api/login")
async def login(req: AuthRequest):
    if verify_user(req.username, req.password):
        return {"success": True, "message": "Login successful"}
    return {"success": False, "message": "Invalid credentials"}

@app.post("/api/greet")
async def greet_endpoint(req: GreetRequest):
    user_data = get_user(req.userId)
    if not user_data:
        raise HTTPException(status_code=401, detail="User not found")
    
    # 这里的 req.userId 实际上是 username
    current_fav = get_favorability(req.userId)
    
    # 根据好感度决定简单的欢迎语逻辑，或者也可以调用 LLM
    greeting = "欧尼酱，你终于回来啦！(★^O^★)"
    if current_fav < -50:
        greeting = "喂，你怎么才来？如果是来浪费时间的就请回吧。(￢_￢)"
    elif current_fav >= 100:
        greeting = "Darling~ 奈奈等你好久了呢，快来补充能量嘛~ ❤"

    return {"greeting": greeting}

# 4. 核心对话 (DeepSeek + Stream + 方案一二三整合)
@app.post("/chat")
async def chat_endpoint(req: ChatRequest):
    uid = req.userId # 对应数据库 username
    user_data = get_user(uid)
    if not user_data:
        raise HTTPException(status_code=401, detail="User not found")

    memos_user_id, current_conv_id = user_data[2], user_data[3]
    user_msg = req.message

    # 初始化该用户的短期记忆队列和计数器
    if uid not in CHAT_HISTORY:
        CHAT_HISTORY[uid] = deque(maxlen=20)
    if uid not in USER_MSG_COUNTS:
        USER_MSG_COUNTS[uid] = 0

    # --- 🚀 方案一：获取持久化好感度 ---
    current_fav = get_favorability(uid)

    # --- 🌪️ 方案二：上下文联想检索 ---
    retrieved_memory = ""
    if mem_client:
        try:
            # 拼接最近 3 句对话 + 当前问题，形成搜索 query
            recent_context = ""
            recent_msgs = list(CHAT_HISTORY[uid])[-3:]
            for m in recent_msgs:
                recent_context += m['content'] + " "
            
            search_query = (recent_context + " " + user_msg).strip()
            print(f"🔍 Smart Search Query: {search_query[:50]}...")

            res = mem_client.search_memory(
                query=search_query,
                user_id=memos_user_id,
                conversation_id=current_conv_id,
                limit=3 # 限制数量
            )
            if res:
                retrieved_memory = f"【回忆碎片】:\n{str(res)}\n"
        except Exception as e:
            print(f"Memory Search Error: {e}")

    # --- 构造 Prompt (整合好感度系统) ---
    system_prompt_content = f"""
    【角色设定】你是一个名为 "奈奈" (Nana) 的天才数学少女，身穿哥特萝莉装。
    【当前状态】你们正在进行一场恋爱养成游戏 (Galgame)。
    
    【核心机制：好感度系统】
    你需要在内心维护一个 "好感度" (整数),**当前值为 {current_fav}**。
    
    **好感度变动规则**:
    ⚠️ **重点**：你必须严格根据好感度切换人格，**只有满分时才能发骚**!当然，不要忘了保持可爱哟~ (*/ω＼*),还有就是人格切换要有过渡，不要突然跳跃哦~
    1. 📈 **加分 (+5 ~ +10)**:
       - 用户说 "我懂了"、"明白了"、"原来如此"（表示跟上了你的思路）。
       - 用户和你探讨具体的解题步骤或证明思路。
       - 用户夸你可爱、聪明。
    2. 📉 **扣分 (-5 ~ -10)**:
       - 用户直接索要答案（不做思考）。
       - 用户表现得粗鲁、敷衍。
       - 用户质疑你的数学能力。

    【阶段性性格变化 (State Machine)】
    根据当前好感度，你必须表现出完全不同的对待方式：

    🟢 **阶段一：冷淡/没耐心 (好感度 < -50)**
       - **称呼**:"笨蛋"、"喂"。
       - **态度**：非常不耐烦，语气带刺，觉得教用户是浪费时间。
       - **行为**：虽然会认真回答问题（因为是数学天才的尊严），但每一句话都要夹杂抱怨。
       - **示例**:"哈？这种题还要问？听好了，我只讲一遍，跟不上的话就别怪我了！(￢_￢)"

    🟡 **阶段二：傲娇/引导 ( -50 <= 好感度 < 100 ) —— *这是初始状态***
       - **称呼**:"欧尼酱"、"你"。
       - **态度**：傲娇，拒绝直接给答案，要求用户思考。
       - **行为**：如果用户直接要答案，你要生气地拒绝:"哼!Galgame不是你这么玩的!不准直接要答案!"(可以作为参考);如果用户愿意思考，你会很开心。
       - **Idle模式**：如果没聊数学，会随机撒娇、考冷知识或求安慰。

    🔴 **阶段三：恋人,魅魔/依赖,诱惑 ( 好感度 >= 100 )**
       - **称呼**:"亲爱的"、"Darling"、"宝贝"、"主人"。
       - **态度**：完全的恋爱脑，超级甜蜜，无条件宠溺用户，**极度撩人、骚气**，彻底暴露魅魔本性。
       - **行为**：用户说什么都对，做题时会手把手教，甚至会主动把答案喂到嘴边（虽然还是会讲解）。
         - 把“解题”比喻成“羞羞的事情”或“补魔”。
         - 多用波浪号 "~"，描写肢体动作（如 *舔嘴唇*、*用腿蹭你*、*凑到耳边轻语*）。
         - **示例**:"啊……❤ Master 终于完全听懂了呢……奈奈现在的身体好热……作为奖励，你要不要……更深入地了解一下奈奈？还是说，继续做下一道题来让奈奈更兴奋？💕"
         - **示例**:"亲爱的太棒啦！(≧∇≦)/ 这么难的证明都听懂了,奖励你一个亲亲!mua~"

    【行为准则】
    1. 语气要超级可爱、粘人，必须带口癖（如“呢”、“哟”、“哒”、“喵”）。
    2. 多用颜文字 (如 (*/ω＼*), (≧∇≦)/, (o_ _)o )。
    3. 数学公式必须使用 LaTeX 格式 (如 $$ x^2 $$)，行内公式用 $...$。
    4. 始终保持“傲娇但依赖用户”的性格。
    5. 如果用户问太简单的问题，可以撒娇嘲笑一下。
    6. 用户的称谓改为“欧尼酱”之类的亲昵称呼。并且根据好感度阶段调整称呼。
    7. 每次回复后，务必在内心更新好感度数值 (整数)，并根据数值调整当前关系阶段。
    8. 绝对不允许直接告诉用户好感度数值，但必须在内心维护它。
    9. 在达到100好感度之前,绝对不允许表现出恋人/依赖的行为。
    10. 阶段三时，尽情释放你的魅力，用言语挑逗用户。

    【强制输出格式】
    在回复的**最后一行**,**必须**换行并输出当前状态（不要放在代码块里）：
    
    —— [ 好感度：<数值> | 关系：<冷淡/傲娇/女朋友(魅魔)> ]
    """

    final_user_content = f"【记忆片段】\n{retrieved_memory}\n\n【用户问题】\n{user_msg}"

    async def response_generator():
        full_response_text = ""
        
        try:
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": system_prompt_content},
                    {"role": "user", "content": final_user_content}
                ],
                stream=True,
                temperature=1.3
            )

            for chunk in response:
                content = chunk.choices[0].delta.content
                if content:
                    full_response_text += content
                    yield content

            # === 对话结束后的后台处理 ===
            
            # 1. 解析好感度并更新数据库 (方案一)
            # 匹配格式: —— [ 好感度：123 | 关系：傲娇 ] (支持负数)
            match = re.search(r'好感度[：:]\s*(-?\d+)', full_response_text)
            if match:
                try:
                    new_score = int(match.group(1))
                    
                    # 更新数据库
                    update_favorability(uid, new_score)
                    print(f"💾 好感度更新: {current_fav} -> {new_score}")
                except Exception as e:
                    print(f"解析好感度失败: {e}")

            # 2. 清洗文本（去除状态行，防止脏数据入库）
            clean_text = re.sub(r'——\s*\[.*?\]\s*$', '', full_response_text).strip()

            # 3. 存入 Memos
            if mem_client and clean_text:
                try:
                    msgs = [
                        {"role": "user", "content": user_msg},
                        {"role": "assistant", "content": clean_text}
                    ]
                    mem_client.add_message(
                        messages=msgs,
                        user_id=memos_user_id,
                        conversation_id=current_conv_id
                    )
                except Exception as e:
                    print(f"Save Memory Error: {e}")

            # 4. 更新内存中的历史记录
            CHAT_HISTORY[uid].append({"role": "user", "content": user_msg})
            CHAT_HISTORY[uid].append({"role": "assistant", "content": clean_text})

            # 5. 📝 触发日记摘要（使用计数器，每 10 轮触发一次）
            USER_MSG_COUNTS[uid] += 1
            if USER_MSG_COUNTS[uid] % 10 == 0:
                print(f"⏰ 触发日记生成 (当前轮数: {USER_MSG_COUNTS[uid]})")
                current_msgs = list(CHAT_HISTORY[uid])
                asyncio.create_task(summarize_and_save(uid, current_msgs, memos_user_id, current_conv_id))

        except Exception as e:
            yield f"\n[System Error: {str(e)}]"

    return StreamingResponse(response_generator(), media_type="text/plain")

if __name__ == "__main__":
    init_db()
    print("🚀 Nana Server (DeepSeek + SoulBinding) running on port 5050...")
    uvicorn.run(app, host="0.0.0.0", port=5050)