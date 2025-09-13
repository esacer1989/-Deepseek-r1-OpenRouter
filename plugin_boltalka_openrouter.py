# Болталка с DeepSeek R1 через OpenRouter
# author: Vladislav Janvarev

import os
import time
import threading
import requests
import json
from vacore import VACore

modname = os.path.basename(__file__)[:-3] # calculating modname

# Глобальные переменные для управления диалогом
active_session = False
last_interaction_time = 0
session_timeout = 180  # 3 минуты в секундах
session_thread = None
conversation_history = []  # История диалога для контекста

# функция на старте
def start(core:VACore):
    manifest = {
        "name": "Болталка с DeepSeek R1",
        "version": "1.7",
        "require_online": True,

        "default_options": {
            "apiKey": "", # API ключ OpenRouter
            "siteUrl": "https://your-site.com", 
            "siteName": "Voice Assistant", 
            "timeout_minutes": 3, 
            "model": "deepseek/deepseek-r1:free", 
        },

        "commands": {
            "поболтаем|поговорим": run_start,
            "пока|отмена|закончим|хватит|стоп": handle_exit_command,
        }
    }
    return manifest

def start_with_options(core:VACore, manifest:dict):
    pass

def run_start(core:VACore, phrase:str):
    global active_session, last_interaction_time, session_thread, session_timeout, conversation_history
    
    options = core.plugin_options(modname)

    if not options["apiKey"]:
        core.play_voice_assistant_speech("Нужен ключ API для доступа к OpenRouter")
        return

    session_timeout = options.get("timeout_minutes", 3) * 60

    if not active_session:
        active_session = True
        last_interaction_time = time.time()
        conversation_history = []
        
        conversation_history.append({
            "role": "system", 
            "content": "Ты Ирина голосовой помощник. Отвечай кратко и озвучивая только важную информацию."
        })
        
        if session_thread is None or not session_thread.is_alive():
            session_thread = threading.Thread(target=check_session_timeout, args=(core,), daemon=True)
            session_thread.start()
        
        if phrase == "":
            core.play_voice_assistant_speech("Да, давай поболтаем! Говорите ваше сообщение. Скажите 'пока' чтобы закончить.")
            core.context_set(boltalka)
        else:
            boltalka(core, phrase)
    else:
        boltalka(core, phrase)

def check_session_timeout(core:VACore):
    global active_session, last_interaction_time, session_timeout
    
    while active_session:
        current_time = time.time()
        if current_time - last_interaction_time > session_timeout:
            active_session = False
            core.play_voice_assistant_speech("Сессия завершена по таймауту. Для нового разговора скажите 'поболтаем'")
            core.context_clear()
            break
        time.sleep(5)

def generate_response(messages, options):
    try:
        headers = {
            "Authorization": f"Bearer {options['apiKey']}",
            "Content-Type": "application/json",
            "HTTP-Referer": options.get("siteUrl", "https://your-site.com"),
            "X-Title": options.get("siteName", "Voice Assistant"),
        }
        
        payload = {
            "model": options.get("model", "deepseek/deepseek-r1:free"),
            "messages": messages,
            "max_tokens": 300,
            "temperature": 0.7,
        }
        
        response = requests.post(
            url="https://openrouter.ai/api/v1/chat/completions",
            headers=headers,
            data=json.dumps(payload),
            timeout=30
        )
        
        response.raise_for_status()
        result = response.json()
        
        return result['choices'][0]['message']['content']
        
    except Exception as e:
        raise Exception(f"Ошибка API: {e}")

def safe_play_voice(core, text):
    """Безопасное воспроизведение голоса с повторными попытками"""
    try:
        core.play_voice_assistant_speech(text)
    except Exception as e:
        print(f"Ошибка озвучивания '{text}': {e}")
        # Просто игнорируем ошибку, чтобы не прерывать диалог

def safe_say(core, text):
    """Безопасное озвучивание ответа нейросети"""
    try:
        # Ограничиваем длину текста для избежания ошибок
        if len(text) > 500:
            text = text[:500] + "..."
        core.say(text)
    except Exception as e:
        print(f"Ошибка озвучивания ответа: {e}")
        print(f"Ответ нейросети: {text}")
        # Пытаемся озвучить хотя бы часть
        try:
            if len(text) > 100:
                core.say(text[:100] + "...")
        except:
            pass

def handle_exit_command(core:VACore, phrase:str):
    global active_session
    exit_commands = ["отмена", "пока", "закончим", "хватит", "стоп"]
    
    if any(cmd in phrase.lower() for cmd in exit_commands):
        active_session = False
        safe_play_voice(core, "До свидания!")
        core.context_clear()
        return True
    return False

def boltalka(core:VACore, phrase:str):
    global active_session, last_interaction_time, conversation_history
    
    # Проверяем команды выхода ПЕРВЫМИ
    if handle_exit_command(core, phrase):
        return
    
    if not active_session:
        run_start(core, phrase)
        return
    
    last_interaction_time = time.time()
    
    options = core.plugin_options(modname)
    
    try:
        safe_play_voice(core, "Думаю")
        
        conversation_history.append({"role": "user", "content": phrase})
        
        response = generate_response(conversation_history, options)
        
        conversation_history.append({"role": "assistant", "content": response})
        
        # Ограничиваем историю
        if len(conversation_history) > 6:
            system_msg = conversation_history[0]
            recent_msgs = conversation_history[-5:]
            conversation_history = [system_msg] + recent_msgs
        
        last_interaction_time = time.time()
        
        safe_say(core, response)
        
        core.context_set(boltalka)
        safe_play_voice(core, "Что ещё?")

    except Exception as e:
        print(f"Ошибка в boltalka: {e}")
        error_msg = str(e)
        
        if "429" in error_msg or "Many" in error_msg:
            safe_play_voice(core, "Слишком много запросов")
        elif "timeout" in error_msg.lower():
            safe_play_voice(core, "Нет ответа от сервера")
        else:
            safe_play_voice(core, "Ошибка связи")
        
        core.context_set(boltalka)

# Дополнительная функция для очистки временных файлов
def cleanup_temp_files(core):
    """Очистка временных WAV файлов"""
    try:
        temp_dir = os.path.join(os.path.dirname(__file__), "../temp")
        if os.path.exists(temp_dir):
            for file in os.listdir(temp_dir):
                if file.startswith("vacore_") and file.endswith(".wav"):
                    file_path = os.path.join(temp_dir, file)
                    try:
                        os.remove(file_path)
                    except:
                        pass
    except Exception as e:
        print(f"Ошибка очистки временных файлов: {e}")

# Вызываем очистку при старте
cleanup_temp_files(None)
