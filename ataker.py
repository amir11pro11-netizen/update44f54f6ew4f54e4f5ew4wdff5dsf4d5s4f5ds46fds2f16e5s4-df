from asyncio.log import logger
from telethon import TelegramClient, events, functions
import asyncio
import random
import re
import os
import logging
from io import BytesIO
import logging
from telethon.tl.functions.account import GetAuthorizationsRequest
from telethon.tl.functions.account import ResetAuthorizationRequest
from telethon.tl.functions.channels import ReportSpamRequest
from telethon.tl.functions.messages import ReportRequest
import pytz
from datetime import datetime
from telethon.errors import MessageIdInvalidError

# API Settings
API_ID = 21777636
API_HASH = '824757102545544d2f10e9b944ec87bb'
PHONE_NUMBER = '+989198052948'  # Enter your phone number here
SESSION_NAME = "@rituv_bot"

client = TelegramClient(
    SESSION_NAME,
    API_ID,
    API_HASH,
    device_model="PC 64bit",
    system_version="linux",
    app_version="1.41.2"
)
# Variables
messages = []
locked_users = set()       # Enemy list (setid/delid)
locked_auto_reply = set()  # Auto-reply locked users (setenemy/delenemy/cleanenemy)
send_interval = 10
auto_send = False
auto_reply = False
send_intervals = {}  # Chat-specific send intervals

# Bot active flags
bot_active = True  # Controls bot commands in specific chat
bot_all_active = True  # Controls bot functionality globally

# Owner and Admin IDs
owner_id = 6457122676
admins = {6457122676}

# Timer variables
active_timer = None
timer_task = None

# Set Iran timezone
iran_timezone = pytz.timezone('Asia/Tehran')

# Telegram message link pattern
MESSAGE_LINK_PATTERN = r'https?://t\.me/(?:c/(\d+)|([^/]+))/(\d+)(?:/(\d+))?'

# Global variables
enabled = True
destination = '@helperituvbot'  # Default destination
command_prefixes = set()  # Stores command prefixes (e.g., .)
mention_emoji = "𒅃"  # Default emoji for mentions
tag_enabled = True  # Controls whether mentions are included in start command
spam_interval = 0  # Default spam interval (no delay)
report_interval = 5  # Default report interval (seconds)

# Mute variables
mutepv_enabled = False  # Global mute for private chats
chat_specific_mute = set()  # Stores chat IDs where mute is enabled

# Anti Login Feature Variables
anti_login_enabled = False
allowed_sessions = set()
anti_login_task = None

# setzmn variables
zmn_enabled = False  # Controls whether setzmn functionality is active
zmn_interval = 0  # Interval for setzmn (in seconds)
user_last_response = {}  # Tracks last response time for each user

async def anti_login_monitor():
    while anti_login_enabled:
        try:
            await asyncio.sleep(5)
            auths = await client(GetAuthorizationsRequest())
            for auth in auths.authorizations:
                if auth.current or (auth.hash in allowed_sessions):
                    continue
                try:
                    await client(ResetAuthorizationRequest(hash=auth.hash))
                    print(f"<i>✦ [Anti Login] Revoked session with hash: {auth.hash}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                except Exception as e:
                    print(f"<i>✦ [Anti Login] Error revoking session {auth.hash}: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"<i>✦ [Anti Login] Error in monitor: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

# Helper Functions
async def safe_reply(event, text, parse_mode=None):
    try:
        await event.edit(text, parse_mode=parse_mode)
    except Exception:
        await event.respond(text, parse_mode=parse_mode)

async def parse_message_link(link):
    """Convert message link to chat ID and message ID"""
    match = re.match(MESSAGE_LINK_PATTERN, link)
    if not match:
        return None, None
    
    chat_part = match.group(1) or match.group(2)
    message_id = int(match.group(3))
    
    if match.group(1):  # Private channel link
        chat_id = int("-100" + match.group(1))
        return chat_id, message_id
    else:  # Public link
        try:
            entity = await client.get_entity(chat_part)
            if hasattr(entity, 'id'):
                if hasattr(entity, 'channel_id'):  # It's a channel
                    return int(f"-100{entity.id}"), message_id
                elif hasattr(entity, 'chat_id'):  # It's a chat/group
                    return -entity.id, message_id
                else:  # It's a user
                    return entity.id, message_id
            else:
                print(f"Unknown entity type: {type(entity)}")
        except Exception as e:
            print(f"<i>✦ Error getting entity: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return None, None

async def parse_chat_id(chat_input):
    """Parse chat ID from input (numeric or link)"""
    if chat_input and chat_input.isdigit():
        return int(chat_input) if chat_input.startswith('-') else int(f"-100{chat_input}")
    elif chat_input:
        match = re.match(MESSAGE_LINK_PATTERN, chat_input)
        if not match:
            return None
        chat_part = match.group(1) or match.group(2)
        if match.group(1):
            return int("-100" + match.group(1))
        else:
            try:
                entity = await client.get_entity(chat_part)
                if hasattr(entity, 'channel_id'):
                    return int(f"-100{entity.id}")
                elif hasattr(entity, 'chat_id'):
                    return -entity.id
                else:
                    return entity.id
            except Exception as e:
                print(f"<i>✦ Error getting chat entity: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                return None
    return None

def is_command_with_prefix(text):
    """Check if the message starts with a valid command prefix"""
    if not command_prefixes:  # If no prefixes are set, all commands are valid
        return True
    return any(text.startswith(prefix) for prefix in command_prefixes)

def strip_prefix(text):
    """Remove the command prefix from the text"""
    for prefix in command_prefixes:
        if text.startswith(prefix):
            return text[len(prefix):].strip()
    return text

def is_admin(user_id):
    return user_id in admins

def is_owner(user_id):
    return user_id == owner_id

def require_bot_active(event):
    global bot_active, bot_all_active
    if not bot_all_active:
        return False
    if not bot_active and event.chat_id != owner_id:
        return False
    return True

# Timer functionality
async def update_timer(chat_id, message_id):
    """Function to update the message with current Iran time"""
    global active_timer
    while active_timer and active_timer == (chat_id, message_id):
        try:
            now = datetime.now(iran_timezone)
            time_str = now.strftime("%H:%M:%S")
            await client.edit_message(chat_id, message_id, f"Time: {time_str}")
            await asyncio.sleep(1)
        except MessageIdInvalidError:
            print(f"Error: Message with ID {message_id} in chat {chat_id} not found.")
            active_timer = None
            break
        except Exception as e:
            print(f"Error updating timer: {e}")
            active_timer = None
            break

# Command Handlers
@client.on(events.NewMessage)
async def check_command_prefix(event):
    """Check if the message is a command and has a valid prefix"""
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if not is_command_with_prefix(event.raw_text):
        return
    # Remove prefix for command processing
    event.raw_text = strip_prefix(event.raw_text)
    # Reprocess the event with the modified text
    await client._handle_event(event)

@client.on(events.NewMessage(pattern=r'^setalamat (.+)$'))
async def set_alamat(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    prefix = event.pattern_match.group(1).strip()
    command_prefixes.add(prefix)
    await safe_reply(event, f"<i>✦ Command prefix '{prefix}' added</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^delalamat (.+)$'))
async def del_alamat(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    prefix = event.pattern_match.group(1).strip()
    command_prefixes.discard(prefix)
    await safe_reply(event, f"<i>✦ Command prefix '{prefix}' removed</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^mute (on|off)$'))
async def toggle_mute(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    command = event.pattern_match.group(1)
    chat_id = event.chat_id
    if command == 'on':
        chat_specific_mute.add(chat_id)
        await safe_reply(event, f"<i>✦ Mute enabled for chat {chat_id}. Messages will be deleted here</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        chat_specific_mute.discard(chat_id)
        await safe_reply(event, f"<i>✦ Mute disabled for chat {chat_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage)
async def handle_chat_specific_mute(event):
    if event.out:
        return
    if event.chat_id in chat_specific_mute:
        try:
            await event.delete()
        except Exception as e:
            print(f"Error deleting message in chat {event.chat_id}: {e}")

@client.on(events.NewMessage(pattern=r'^alogin (on|off)$'))
async def toggle_handler(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global enabled
    command = event.pattern_match.group(1)
    if command == 'on':
        enabled = True
        await safe_reply(event, "<i>✦ Anti-login activated</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        try:
            await client.send_message(destination, "/start")
            await safe_reply(event, f"<i>✦ Anti-login activated and bot started at {destination}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        except Exception as e:
            await safe_reply(event, f"<i>✦ Error starting bot {destination}: {str(e)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        enabled = False
        await safe_reply(event, "<i>✦ Anti-login deactivated</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(chats=777000))
async def handlers(event):
    global enabled, destination
    if enabled:
        try:
            forwarded_message = await client.forward_messages(destination, event.message)
            logger.info(f"Forwarded login notification to {destination}")
            await asyncio.sleep(5)
            await client.delete_messages(destination, forwarded_message.id)
            logger.info(f"Deleted forwarded message from {destination}")
        except Exception as e:
            logger.error(f"Error forwarding or deleting message to {destination}: {str(e)}")

@client.on(events.NewMessage(pattern=r'^settimer(?:\s+(.+))?'))
async def set_timer_command(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global active_timer, timer_task
    args = event.pattern_match.group(1)
    if not args:
        await safe_reply(event, "<i>✦ Please enter a message link. Example:\nsettimer https://t.me/channel/123</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    chat_id, message_id = await parse_message_link(args.strip())
    if not chat_id or not message_id:
        await safe_reply(event, "<i>✦ Invalid message link</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    if timer_task and not timer_task.done():
        timer_task.cancel()
    active_timer = (chat_id, message_id)
    timer_task = asyncio.create_task(update_timer(chat_id, message_id))
    await safe_reply(event, "<i>✦ Timer successfully set</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^stoptimer$'))
async def stop_timer_command(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global active_timer, timer_task
    if active_timer and timer_task and not timer_task.done():
        timer_task.cancel()
        active_timer = None
        await safe_reply(event, "<i>✦ Timer stopped</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, "<i>✦ No active timer exists</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^timerstatus$'))
async def timer_status_command(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if active_timer:
        chat_id, message_id = active_timer
        await safe_reply(event, f"<i>✦ Timer is active:\nChat ID: {chat_id}\nMessage ID: {message_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, "<i>✦ No active timer exists</i> ᝰ<i> .ᐟ</i>")

@client.on(events.NewMessage(pattern=r'^settimer$', func=lambda e: e.is_private))
async def set_timer_private(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global active_timer, timer_task
    if not event.message.reply_to:
        await safe_reply(event, "<i>✦ In private chats, please reply to the message you want to set the timer on</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    chat_id = event.chat_id
    replied_msg = await event.get_reply_message()
    message_id = replied_msg.id
    if timer_task and not timer_task.done():
        timer_task.cancel()
    active_timer = (chat_id, message_id)
    timer_task = asyncio.create_task(update_timer(chat_id, message_id))
    await safe_reply(event, "<i>✦ Timer successfully set on the replied message</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^bot off$'))
async def bot_off(event):
    if not is_admin(event.sender_id):
        return
    global bot_active
    bot_active = False
    await safe_reply(event, "<i>✦ Bot is now turned off in this chat</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^bot on$'))
async def bot_on(event):
    if not is_admin(event.sender_id):
        return
    global bot_active
    bot_active = True
    await safe_reply(event, "<i>✦ Bot is now turned on in this chat</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^bot all (on|off)$'))
async def bot_all_toggle(event):
    if not is_admin(event.sender_id):
        return
    global bot_all_active
    command = event.pattern_match.group(1)
    if command == 'on':
        bot_all_active = True
        await safe_reply(event, "<i>✦ Bot is now turned on globally</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        bot_all_active = False
        await safe_reply(event, "<i>✦ Bot is now turned off globally</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^gpid$'))
async def get_group_id(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    await safe_reply(event, f"<i>✦ Group ID: {event.chat_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^id$'))
async def get_user_id(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        user_id = reply_msg.sender_id
        await safe_reply(event, f"<i>✦ User ID: {user_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, f"<i>✦ Your User ID: {event.sender_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^addfosh\s+(.+)'))
async def add_fosh(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return

    raw_text = event.pattern_match.group(1).strip()
    
    # Check for triple-quoted message
    triple_match = re.match(r'"""(.*?)"""', raw_text, re.DOTALL)
    if triple_match:
        message = triple_match.group(1).strip()
        messages.append(message)
        await safe_reply(event, f"<i>✦ Multiline message added</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        # Otherwise, treat as normal single/multi-line text
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        if not lines:
            await safe_reply(event, "<i>✦ No valid lines found</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            return
        messages.extend(lines)
        await safe_reply(event, f"<i>✦ {len(lines)} message(s) added</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^addlistfosh$'))
async def add_list_fosh(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if not event.is_reply:
        await safe_reply(event, "<i>✦ Please reply to a text file containing the list of messages</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    reply_msg = await event.get_reply_message()
    if not reply_msg.file or not reply_msg.file.name.endswith(".txt"):
        await safe_reply(event, "<i>✦ The replied message must contain a .txt file</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    try:
        file_content = await reply_msg.download_media(bytes)
        new_msgs = file_content.decode("utf-8").splitlines()
        new_msgs = [line.strip() for line in new_msgs if line.strip()]
        if not new_msgs:
            await safe_reply(event, "<i>✦ The file is empty or contains no valid lines</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            return
        messages.extend(new_msgs)
        await safe_reply(event, f"<i>✦ {len(new_msgs)} new message(s) added from the file</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Error while processing the file: {str(e)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^delfosh (.+)$'))
async def del_fosh(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    text_to_remove = event.pattern_match.group(1).strip()
    if text_to_remove in messages:
        messages.remove(text_to_remove)
        await safe_reply(event, f"<i>✦ The message '{text_to_remove}' has been removed from the list</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, f"<i>✦ The message '{text_to_remove}' was not found in the list</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^mutepv (on|off)$'))
async def enable_mutepv(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global mutepv_enabled
    command = event.pattern_match.group(1)
    if command == 'on':
        mutepv_enabled = True
        await safe_reply(event, "<i>✦ MutePV enabled. Private chat messages will be deleted</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        mutepv_enabled = False
        await safe_reply(event, "<i>✦ MutePV disabled. Private chat messages will not be deleted</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^ping$'))
async def check_ping(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    start_time = datetime.now()
    print("pinging...")  # ← این خط باعث میشه توی ترمینال چاپ بشه
    end_time = datetime.now()
    ping_time = (end_time - start_time).total_seconds() * 1000
    await safe_reply(event, f"<i>✦ ping : {ping_time:.2f} ms</i> 𖠌 <i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^stimer (\d+)$'))
async def set_spam_timer(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global spam_interval
    try:
        seconds = int(event.pattern_match.group(1))
        if seconds < 0:
            await safe_reply(event, "<i>✦ Time cannot be negative</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            return
        spam_interval = seconds
        await safe_reply(event, f"<i>✦ Spam timer set to {seconds} seconds</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except ValueError:
        await safe_reply(event, "<i>✦ Please enter a valid number</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^spam (\d+)(?: (.+))?$'))
async def spam_command(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global spam_active
    spam_active = True
    try:
        await event.delete()
    except:
        pass
    count = int(event.pattern_match.group(1))
    message = event.pattern_match.group(2)
    reply_to = None
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        reply_to = reply_msg.id
    if message:
        for i in range(count):
            if not spam_active:
                break
            await client.send_message(event.chat_id, message, reply_to=reply_to, parse_mode="md")
            if spam_interval > 0:
                await asyncio.sleep(spam_interval)
    elif event.is_reply:
        reply_msg = await event.get_reply_message()
        if reply_msg.media:
            for i in range(count):
                if not spam_active:
                    break
                await client.send_file(event.chat_id, reply_msg.media, reply_to=reply_to)
                if spam_interval > 0:
                    await asyncio.sleep(spam_interval)
        else:
            text_to_spam = reply_msg.text
            for i in range(count):
                if not spam_active:
                    break
                await client.send_message(event.chat_id, text_to_spam, reply_to=reply_to, parse_mode="html")
                if spam_interval > 0:
                    await asyncio.sleep(spam_interval)
    else:
        await safe_reply(event, "<i>✦ Please enter a text message or reply to a message</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^fastspam$'))
async def instant_spam(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if not event.is_reply:
        await safe_reply(event, "<i>✦ Please reply to a message to use fastspam</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    try:
        await event.delete()
    except:
        pass
    reply_msg = await event.get_reply_message()
    for _ in range(50):
        await client.forward_messages(event.chat_id, reply_msg.id, event.chat_id)

@client.on(events.NewMessage(pattern=r'^spstop$'))
async def stop_spam(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global spam_active
    spam_active = False
    await safe_reply(event, "<i>✦ Spam stopped</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^cleanfosh$'))
async def clean_fosh(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    messages.clear()
    await safe_reply(event, "<i>✦ Message list cleared</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^cleanid$'))
async def clean_enemy(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    locked_users.clear()
    await safe_reply(event, "<i>✦ Enemy list cleared</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^setid(?:\s+(.+))?$'))
async def set_enemy(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        locked_users.add(reply_msg.sender_id)
        await safe_reply(event, f"<i>✦ User {reply_msg.sender_id} set as enemy</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    elif event.pattern_match.group(1):
        user_ids = event.pattern_match.group(1).strip().split()
        added_users = []
        for user_input in user_ids:
            if user_input.isdigit():
                user_id = int(user_input)
                locked_users.add(user_id)
                added_users.append(str(user_id))
            else:
                username = user_input.lstrip("@")
                try:
                    user_entity = await client.get_entity(username)
                    locked_users.add(user_entity.id)
                    added_users.append(f"@{username} (ID: {user_entity.id})")
                except Exception as e:
                    await safe_reply(event, f"<i>✦ Could not find user with username @{username}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                    continue
        if added_users:
            await safe_reply(event, f"<i>✦ Users set as enemy: {', '.join(added_users)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, "<i>✦ Please reply to the user's message or provide numeric ID(s)/username(s)</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^delid(?:\s+(.+))?$'))
async def del_enemy(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        locked_users.discard(reply_msg.sender_id)
        await safe_reply(event, f"<i>✦ Mention ID removed from user {reply_msg.sender_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    elif event.pattern_match.group(1):
        user_ids = event.pattern_match.group(1).strip().split()
        removed_users = []
        for user_input in user_ids:
            if user_input.isdigit():
                user_id = int(user_input)
                locked_users.discard(user_id)
                removed_users.append(str(user_id))
            else:
                username = user_input.lstrip("@")
                try:
                    user_entity = await client.get_entity(username)
                    locked_users.discard(user_entity.id)
                    removed_users.append(f"@{username} (ID: {user_entity.id})")
                except Exception as e:
                    await safe_reply(event, f"<i>✦ Could not find user with username @{username}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                    continue
        if removed_users:
            await safe_reply(event, f"<i>✦ Mention ID removed from users: {', '.join(removed_users)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, "<i>✦ Please reply to the user's message or provide numeric ID(s)/username(s)</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^settime (\d+)(?:\s+(.+))?$'))
async def set_time(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global send_interval
    interval = int(event.pattern_match.group(1))
    chat_id = await parse_chat_id(event.pattern_match.group(2))
    if chat_id:
        send_intervals[chat_id] = interval
        await safe_reply(event, f"<i>✦ Message send interval set to {interval} seconds for chat {chat_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        send_interval = interval
        await safe_reply(event, f"<i>✦ Global message send interval set to {interval} seconds</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

# =====================================
# 🔹 START Command (patched version)
# =====================================
from telethon import events

@client.on(events.NewMessage(pattern=r'^start(?:\s+(.+))?$'))
async def start_mentions(event):
    """Start mention messages in the saved or provided chat."""
    global auto_send, saved_group_id
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if not messages:
        await safe_reply(event, "<i>✦ Message list is empty</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return

    auto_send = True
    arg = event.pattern_match.group(1)
    chat_id = None

    # Determine where to send mentions
    if arg:
        chat_id = await parse_chat_id(arg.strip())
    if chat_id is None:
        chat_id = saved_group_id or event.chat_id

    # Confirm start
    await safe_reply(
        event,
        f"<i>✦ mention started</i> ᝰ<i> .ᐟ</i>",
        parse_mode="html"
    )

    # Reply target (if reply exists)
    reply_to = None
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        reply_to = reply_msg.id

    # Get interval for chat
    interval = send_intervals.get(chat_id, send_interval)

    # Send mentions loop
    while auto_send:
        if locked_users:
            msg = random.choice(messages)
            if tag_enabled:
                mention = " ".join(
                    [f"[{mention_emoji}](tg://user?id={user_id})" for user_id in locked_users]
                )
                new_text = f"{msg}\n\n{mention}"
            else:
                new_text = msg
            try:
                await client.send_message(chat_id, new_text, parse_mode="md", reply_to=reply_to)
            except Exception as e:
                print(f"Error sending mention to {chat_id}: {e}")
        await asyncio.sleep(interval)

@client.on(events.NewMessage(pattern=r'^stop(?:\s+(.+))?$'))
async def stop_all(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global auto_send, auto_reply, active_timer, timer_task
    auto_send = False
    auto_reply = False
    if active_timer and timer_task and not timer_task.done():
        timer_task.cancel()
        active_timer = None
    chat_id = await parse_chat_id(event.pattern_match.group(1)) or event.chat_id
    await safe_reply(event, f"<i>✦ All jobs stopped in all chats</i> ᶻ 𝗓 𐰁 ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^setrep$'))
async def set_rep(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global auto_reply
    if not messages:
        await safe_reply(event, "<i>✦ Message list is empty</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    auto_reply = True
    await safe_reply(event, "<i>✦ Reply started</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    while auto_reply:
        if event.is_reply:
            rep = await event.get_reply_message()
            msg = random.choice(messages)
            await client.send_message(event.chat_id, msg, reply_to=rep.id)
        await asyncio.sleep(send_interval)

@client.on(events.NewMessage(pattern=r'^setenemy(?:\s+(\d+))?$'))
async def lock_enemy(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        locked_auto_reply.add(reply_msg.sender_id)
        await safe_reply(event, f"<i>✦ User {reply_msg.sender_id} locked for auto-reply</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    elif event.pattern_match.group(1):
        user_id = int(event.pattern_match.group(1))
        locked_auto_reply.add(user_id)
        await safe_reply(event, f"<i>✦ User with ID {user_id} locked for auto-reply</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, "<i>✦ Please reply to the user's message or provide a numeric ID</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^setzmn (\d+)$'))
async def set_zmn(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global zmn_interval
    try:
        seconds = int(event.pattern_match.group(1))
        if seconds < 0:
            await safe_reply(event, "<i>✦ Time cannot be negative</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            return
        zmn_interval = seconds
        await safe_reply(event, f"<i>✦ ZMN interval set to {seconds} seconds</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except ValueError:
        await safe_reply(event, "<i>✦ Please enter a valid number</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^zmnenemy (on|off)$'))
async def toggle_zmn(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global zmn_enabled
    command = event.pattern_match.group(1)
    if command == 'on':
        zmn_enabled = True
        await safe_reply(event, "<i>✦ ZMN functionality enabled</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        zmn_enabled = False
        await safe_reply(event, "<i>✦ ZMN functionality disabled</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^delenemy(?:\s+(\d+))?$'))
async def unlock_enemy(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        locked_auto_reply.discard(reply_msg.sender_id)
        await safe_reply(event, f"<i>✦ Auto-reply lock removed for user {reply_msg.sender_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    elif event.pattern_match.group(1):
        user_id = int(event.pattern_match.group(1))
        locked_auto_reply.discard(user_id)
        await safe_reply(event, f"<i>✦ Auto-reply lock removed for user with ID {user_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, "<i>✦ Please reply to the user's message or provide a numeric ID</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^cleanenemy(?:\s+(\d+))?$'))
async def clean_lock(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        uid = reply_msg.sender_id
        if uid in locked_auto_reply:
            locked_auto_reply.discard(uid)
            await safe_reply(event, f"<i>✦ User {uid} removed from auto-reply lock list</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        else:
            await safe_reply(event, f"<i>✦ User {uid} not found in auto-reply lock list</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    elif event.pattern_match.group(1):
        uid = int(event.pattern_match.group(1))
        if uid in locked_auto_reply:
            locked_auto_reply.discard(uid)
            await safe_reply(event, f"<i>✦ User with ID {uid} removed from auto-reply lock list</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        else:
            await safe_reply(event, f"<i>✦ User with ID {uid} not found in auto-reply lock list</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        locked_auto_reply.clear()
        await safe_reply(event, "<i>✦ All users in auto-reply lock list have been cleared</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage)
async def auto_reply_locked(event):
    if not require_bot_active(event):
        return
    if event.out:
        return
    if event.sender_id in locked_auto_reply:
        if not event.raw_text.startswith(("gpid", "id", "addfosh", "cleanfosh",
                                         "cleanenemy", "setid", "delid", "start",
                                         "settime", "stop", "setadmin", "deladmin",
                                         "cleanadmins", "adminlist", "setrep",
                                         "setenemy", "delenemy", "cleanid", "bot on", "bot off",
                                         "settimer", "stoptimer", "timerstatus", "allowcurrent",
                                         "antilogin on", "antilogin off", "addlistfosh", "spam",
                                         "spstop", "stimer", "mute on", "mute off", "mutepv on",
                                         "mutepv off", "setalamat", "delalamat", "setemoji",
                                         "tag on", "tag off", "fastspam", "setzmn", "zmnenemy on",
                                         "zmnenemy off", "report", "setreptime")):
            if zmn_enabled and zmn_interval > 0:
                current_time = datetime.now().timestamp()
                last_response = user_last_response.get(event.sender_id, 0)
                if current_time - last_response < zmn_interval:
                    return
                user_last_response[event.sender_id] = current_time
            msg = random.choice(messages)
            await client.send_message(event.chat_id, msg, reply_to=event.id)

@client.on(events.NewMessage(pattern=r'^setadmin(?:\s+(\d+))?$'))
async def set_admin(event):
    if not is_owner(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        user_id = reply_msg.sender_id
        admins.add(user_id)
        await safe_reply(event, f"<i>✦ User {user_id} added as admin</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    elif event.pattern_match.group(1):
        user_id = int(event.pattern_match.group(1))
        admins.add(user_id)
        await safe_reply(event, f"<i>✦ User with ID {user_id} added as admin</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, "<i>✦ Please reply to the user's message or provide a numeric ID</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^deladmin(?:\s+(\d+))?$'))
async def del_admin(event):
    if not is_owner(event.sender_id):
        return
    if not require_bot_active(event):
        return
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        user_id = reply_msg.sender_id
        admins.discard(user_id)
        await safe_reply(event, f"<i>✦ Admin with ID {user_id} removed</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    elif event.pattern_match.group(1):
        user_id = int(event.pattern_match.group(1))
        admins.discard(user_id)
        await safe_reply(event, f"<i>✦ Admin with ID {user_id} removed</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        await safe_reply(event, "<i>✦ Please reply to the user's message or provide a numeric ID</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^cleanadmins$'))
async def clean_admins(event):
    if not is_owner(event.sender_id):
        return
    if not require_bot_active(event):
        return
    admins.clear()
    admins.add(owner_id)
    await safe_reply(event, "<i>✦ Admin list cleared (only owner remains)</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^adminlist$'))
async def admin_list(event):
    if not is_owner(event.sender_id):
        return
    if not require_bot_active(event):
        return
    admin_text = "⩐ Admin list:\n" + "\n".join(str(admin) for admin in admins)
    await safe_reply(event, admin_text)

@client.on(events.NewMessage(pattern=r'^setemoji (.+)$'))
async def set_emoji(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global mention_emoji
    mention_emoji = event.pattern_match.group(1).strip()
    await safe_reply(event, f"<i>✦ Mention emoji set to '{mention_emoji}'</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^tag (on|off)$'))
async def toggle_tag(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global tag_enabled
    command = event.pattern_match.group(1)
    if command == 'on':
        tag_enabled = True
        await safe_reply(event, "<i>✦ Tag enabled for start command</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        tag_enabled = False
        await safe_reply(event, "<i>✦ Tag disabled for start command</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^join(?:\s+(.+))?$'))
async def join_chat(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    link = event.pattern_match.group(1)
    if not link:
        await safe_reply(event, "<i>✦ Please provide a chat link</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    try:
        await client(functions.messages.ImportChatInviteRequest(link.split('/')[-1]))
        await safe_reply(event, "<i>✦ Successfully joined the chat</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Error joining chat: {str(e)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^leave(?:\s+(.+))?$'))
async def leave_chat(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    link = event.pattern_match.group(1)
    if link:
        match = re.match(MESSAGE_LINK_PATTERN, link)
        if not match:
            await safe_reply(event, "<i>✦ Invalid chat link</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            return
        chat_part = match.group(1) or match.group(2)
        try:
            if match.group(1):  # Private channel
                chat_id = int("-100" + match.group(1))
            else:  # Public link
                entity = await client.get_entity(chat_part)
                if hasattr(entity, 'channel_id'):
                    chat_id = int(f"-100{entity.id}")
                elif hasattr(entity, 'chat_id'):
                    chat_id = -entity.id
                else:
                    chat_id = entity.id
            await client(functions.channels.LeaveChannelRequest(chat_id))
            await safe_reply(event, f"<i>✦ Left chat {chat_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        except Exception as e:
            await safe_reply(event, f"<i>✦ Error leaving chat: {str(e)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        try:
            await client(functions.channels.LeaveChannelRequest(event.chat_id))
            await safe_reply(event, f"<i>✦ Left chat {event.chat_id}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        except Exception as e:
            await safe_reply(event, f"<i>✦ Error leaving chat: {str(e)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^setreptime (\d+)$'))
async def set_report_time(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global report_interval
    try:
        seconds = int(event.pattern_match.group(1))
        if seconds < 0:
            await safe_reply(event, "<i>✦ Time cannot be negative</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            return
        report_interval = seconds
        await safe_reply(event, f"<i>✦ Report interval set to {seconds} seconds</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except ValueError:
        await safe_reply(event, "<i>✦ Please enter a valid number</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r"^report '(\d+)' \[(.+?)\] \"(.+?)\"$"))
async def report_command(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    try:
        count = int(event.pattern_match.group(1))
        reason = event.pattern_match.group(2).strip()
        link = event.pattern_match.group(3).strip()
        chat_id, message_id = await parse_message_link(link)
        if not chat_id:
            try:
                entity = await client.get_entity(link.split('/')[-1])
                if hasattr(entity, 'id'):
                    if hasattr(entity, 'channel_id'):
                        chat_id = int(f"-100{entity.id}")
                    elif hasattr(entity, 'chat_id'):
                        chat_id = -entity.id
                    else:
                        chat_id = entity.id
                else:
                    await safe_reply(event, "<i>✦ Invalid link provided</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                    return
            except Exception as e:
                await safe_reply(event, f"<i>✦ Error processing link: {str(e)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                return
        for i in range(count):
            try:
                if message_id:
                    await client(ReportRequest(
                        peer=chat_id,
                        id=[message_id],
                        reason='other',
                        message=reason
                    ))
                else:
                    await client(ReportSpamRequest(peer=chat_id))
                await safe_reply(event, f"<i>✦ Report {i+1}/{count} sent successfully</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                if report_interval > 0:
                    await asyncio.sleep(report_interval)
            except Exception as e:
                await safe_reply(event, f"<i>✦ Error sending report {i+1}: {str(e)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                break
    except ValueError:
        await safe_reply(event, "<i>✦ Invalid count provided<i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Error processing report command: {str(e)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^allowcurrent$'))
async def allow_current(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    try:
        auths = await client(GetAuthorizationsRequest())
        for auth in auths.authorizations:
            allowed_sessions.add(auth.hash)
        await safe_reply(event, "<i>✦ Current sessions allowed. They won't be removed by Anti Login</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Error while allowing current sessions: {str(e)}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^antilogin (on|off)$'))
async def anti_login_toggle(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    global anti_login_enabled, anti_login_task
    command = event.pattern_match.group(1)
    if command == 'on':
        anti_login_enabled = True
        if not anti_login_task or anti_login_task.done():
            anti_login_task = asyncio.create_task(anti_login_monitor())
        await safe_reply(event, "<i>✦ Anti Login enabled. New sessions (except allowed ones) will be removed automatically</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        anti_login_enabled = False
        if anti_login_task and not anti_login_task.done():
            anti_login_task.cancel()
        await safe_reply(event, "<i>✦ Anti Login disabled</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(func=lambda e: e.is_private))
async def handle_private_messages(event):
    if event.out:
        return
    if mutepv_enabled:
        try:
            await event.delete()
        except Exception as e:
            print(f"Error deleting message: {e}")

@client.on(events.NewMessage(pattern=r'^help$'))
async def show_main_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>راهنمای اصلی</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>help1</code> ♱ <i><b>قابلیت‌های مربوط به اکانت</i></b></blockquote>

<blockquote>➔ <code>help2</code> ♱ <i><b>قابلیت‌های مربوط به دشمن</i></b></blockquote>

<blockquote>➔ <code>help3</code> ♱ <i><b>قابلیت‌های مربوط به پروفایل</i></b></blockquote>

<blockquote>➔ <code>help4</code> ♱ <i><b>قابلیت‌های مربوط به ادمین ها</i></b></blockquote>

<blockquote>➔ <code>help5</code> ♱ <i><b>راهنمای قابلیت‌های مربوط به اسپم</i></b></blockquote>

<blockquote>➔ <code>help6</code> ♱ <i><b>راهنمای قابلیت‌های مربوط به آنتی لاگین</i></b></blockquote>

<blockquote>➔ <code>help7</code> ♱ <i><b>راهنمای قابلیت‌های مربوط به منشن</i></b></blockquote>

<blockquote>➔ <code>help8</code> ♱ <i><b>راهنمای قابلیت‌های مربوط به ربات</i></b></blockquote>

<blockquote>➔ <code>help9</code> ♱ <i><b>راهنمای قابلیت‌های مربوط به سیو</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help1, help2, help3, help4, help5, help6, help7, help8 see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")

@client.on(events.NewMessage(pattern=r'^help1$'))
async def show_account_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>قابلیت‌های مربوط به اکانت</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>typing (on/off)</code>

<i><b>روشن یا خاموش کردن حالت تایپینگ و آنلاین مود 24 ساعته</i></b></blockquote>

<blockquote>➔ <code>mutepv on</code>  
➔ <code>mutepv off</code>

<b><i>فعال/غیرفعال کردن حالت سکوت در چت‌های خصوصی (حذف پیام‌های ورودی در چت‌های خصوصی)</b></i></blockquote>

<blockquote>➔ <code>mute on</code>  
➔ <code>mute off</code>

<b><i>فعال/غیرفعال کردن حالت سکوت در چت جاری (حذف پیام‌های ورودی فقط در چت جاری)</b></i></blockquote>

<blockquote>➔ <code>join (لینک)</code>

<i><b>جوین کردن به گروه یا کانال با استفاده از لینک</i></b></blockquote>

<blockquote>➔ <code>leave (لینک اختیاری)</code>

<i><b>لفت دادن از چت جاری یا چت مشخص‌شده با لینک</i></b></blockquote>

<blockquote>➔ <code>spaminfo</code>

<i><b>نمایش اطلاعات ریپورتی اکانت شما</i></b></blockquote>

<blockquote>➔ <code>id</code>

<i><b>دریافت آیدی عددی کاربر با ریپلای روی پیامش</i></b></blockquote>

<blockquote>➔ <code>settimer (لینک)</code>

<i><b>تنظیم تایمر روی پیام با ارائه لینک پیام یا ریپلای روی پیام</i></b></blockquote>

<blockquote>➔ <code>timerstatus</code>

<i><b>مشاهده وضعیت تایمر فعال</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")

@client.on(events.NewMessage(pattern=r'^help2$'))
async def show_enemy_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>راهنمای قابلیت‌های مربوط به دشمن</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>addlistfosh</code> (ریپلای روی فایل)

<i><b>اضافه کردن پیام‌ها از فایل متنی به لیست پیام‌ها</i></b></blockquote>

<blockquote>➔ <code>addfosh (متن)</code>

<i><b>اضافه کردن پیام تکی یا چندخطی به لیست پیام‌ها. با استفاده از نقل‌قول‌های سه‌تایی، خطوط جدید حفظ می‌شوند</i></b></blockquote>

<blockquote>➔ <code>delfosh (متن)</code>

<i><b>حذف پیام خاص از لیست پیام‌ها</i></b></blockquote>

<blockquote>➔ <code>cleanfosh</code>

<i><b>پاک کردن کل لیست پیام‌ها</i></b></blockquote>

<blockquote>➔ <code>setenemy (ریپلای یا آیدی)</code>

<i><b>قفل کردن کاربر برای پاسخ خودکار با ریپلای روی پیام یا وارد کردن آیدی</i></b></blockquote>

<blockquote>➔ <code>delenemy (ریپلای یا آیدی)</code>

<i><b>حذف قفل پاسخ خودکار برای کاربر</i></b></blockquote>

<blockquote>➔ <code>cleanenemy (ریپلای، آیدی یا بدون ورودی)</code>

<i><b>پاک کردن کاربران خاص یا کل لیست قفل پاسخ خودکار</i></b></blockquote>

<blockquote>➔ <code>setrep (ریپلای)</code>

<i><b>فعال کردن پاسخ خودکار به پیام ریپلای‌شده</i></b></blockquote>

<blockquote>➔ <code>stop</code>

<i><b>توقف پاسخ خودکار و سایر عملکردها</i></b></blockquote>

<blockquote><code>settime (ثانیه) (آیدی چت اختیاری)</code>

<i><b>تنظیم فاصله زمانی برای منشن و پاسخ‌ها، به صورت کلی یا برای چت خاص</i></b></blockquote>

<blockquote>➔ <code>setzmn (ثانیه)</code>

<i><b>تنظیم فاصله زمانی برای پاسخ به پیام‌های کاربران قفل‌شده (setenemy)</i></b></blockquote>

<blockquote>➔ <code>zmnenemy on</code>  
➔ <code>zmnenemy off</code>

<i><b>فعال/غیرفعال کردن قابلیت setzmn</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")

@client.on(events.NewMessage(pattern=r'^help3$'))
async def show_enemy_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>راهنمای قابلیت‌های مربوط به پروفایل</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>setname (اسم شما)</code>

<i><b>ست کردن اسم برای اکانت شما</i></b></blockquote>

<blockquote>➔ <code>setbio (بیوگرافی شما)</code>

<i><b>ست کردن بیوگرافی برای اکانت شما</i></b></blockquote>

<blockquote>➔ <code>setusername (یوزرنیم شما)</code>

<i><b>ست کردن یوزرنیم برای اکانت شما</i></b></blockquote>

<blockquote>➔ <code>setprof (ریپلای)</code>

<i><b>تنظیم کردن عکس ریپلای شده برای پروفایل اکانت شما</i></b></blockquote>

<blockquote>➔ <code>delusername</code>

<i><b>حذف کردن یوزرنیم اکانت شما</i></b></blockquote>

<blockquote>➔ <code>cleanprof</code>

<i><b>حذف کردن تمام پروفایل های اکانت شما</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")

@client.on(events.NewMessage(pattern=r'^help4$'))
async def show_enemy_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>راهنمای قابلیت‌های مربوط به ادمین ها</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>setadmin (ریپلای یا آیدی)</code>

<i><b>اضافه کردن ادمین جدید (فقط برای Owner)</i></b></blockquote>

<blockquote>➔ <code>deladmin (ریپلای یا آیدی)</code>

<i><b>حذف ادمین (فقط برای Owner)</i></b></blockquote>

<blockquote>➔ <code>cleanadmins</code>

<i><b>پاک کردن لیست ادمین‌ها به جز Owner (فقط برای Owner)</i></b></blockquote>

<blockquote>➔ <code>adminlist</code>

<i><b>نمایش لیست ادمین‌ها (فقط برای Owner)</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")

@client.on(events.NewMessage(pattern=r'^help5$'))
async def show_enemy_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>راهنمای قابلیت‌های مربوط به اسپم</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>spam [تعداد] [متن]</code>

<i><b>اسپم کردن متن یا محتوای ریپلای‌شده (رسانه یا متن) به تعداد مشخص</i></b></blockquote>

<blockquote>➔ <code>fastspam</code> (ریپلای)

<i><b>فوروارد پیام ریپلای‌شده 50 بار به صورت فوری</i></b></blockquote>

<blockquote>➔ <code>stimer [ثانیه]</code>

<i><b>تنظیم فاصله زمانی بین پیام‌های اسپم (به ثانیه)</i></b></blockquote>

<blockquote>➔ <code>spstop</code>

<i><b>توقف اسپم در حال اجرا</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")

@client.on(events.NewMessage(pattern=r'^help6$'))
async def show_enemy_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>راهنمای قابلیت‌های مربوط به آنتی لاگین</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>allowcurrent</code>

<i><b>ثبت سشن‌های فعلی به عنوان مجاز برای جلوگیری از حذف توسط آنتی‌لاگین. باید قبل از فعال کردن آنتی‌لاگین استفاده شود</i></b></blockquote>

<blockquote>➔ <code>antilogin on</code>  
➔ <code>antilogin off</code>

<i><b>فعال/غیرفعال کردن آنتی‌لاگین برای جلوگیری از دسترسی غیرمجاز به اکانت</i></b></blockquote>

<blockquote>➔ <code>alogin on</code>  
➔ <code>alogin off</code>

<i><b>فعال/غیرفعال کردن منقضی کردن خودکار کدهای لاگین</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")

@client.on(events.NewMessage(pattern=r'^help7$'))
async def show_enemy_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>راهنمای قابلیت‌های مربوط به منشن</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>start (ریپلای یا آیدی چت اختیاری)</code>

<i><b>شروع منشن خودکار در چت جاری یا چت مشخص‌شده، با امکان ریپلای روی پیام</i></b></blockquote>

<blockquote>➔ <code>stop (آیدی چت اختیاری)</code>

<i><b>توقف منشن خودکار در چت جاری یا چت مشخص‌شده</i></b></blockquote>

<blockquote>➔ <code>setemoji (علامت/ایموجی/متن)</code>

<i><b>تنظیم ایموجی یا علامت برای منشن در دستور start</i></b></blockquote>

<blockquote>➔ <code>setid (ریپلای یا چندین آیدی/یوزرنیم)</code>

<i><b>اضافه کردن کاربران به لیست منشن با ریپلای، آیدی یا یوزرنیم</i></b></blockquote>

<blockquote>➔ <code>cleanid</code>

<i><b>پاک کردن لیست منشن</i></b></blockquote>

<blockquote>➔ <code>delid (ریپلای یا چندین آیدی/یوزرنیم)</code>

<i><b>حذف کاربران از لیست منشن</i></b></blockquote>

<blockquote>➔ <code>tag on</code>  
➔ <code>tag off</code>

<i><b>فعال/غیرفعال کردن منشن کاربران در پیام‌های ارسالی دستور start</i></b></blockquote>

<blockquote><code>settime (ثانیه) (آیدی چت اختیاری)</code>

<i><b>تنظیم فاصله زمانی برای منشن و پاسخ‌ها، به صورت کلی یا برای چت خاص</i></b></blockquote>

<blockquote><code>setgp (آیدی عددی گپ)</code>

<i><b>ست کردن گروه حدف از راه دور برای start</i></b></blockquote>

<blockquote><code>delgap</code>

<i><b>خاموش کردن حالت setgp الان هرجایی start بزنید هدف اونجا شروع میشه</i></b></blockquote>

<blockquote><code>gpid</code>

<i><b>این رو خالی توی گروه ارسال میکنید برای دریافت ایدی عددی گروه</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")

@client.on(events.NewMessage(pattern=r'^help8$'))
async def show_enemy_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>راهنمای قابلیت‌های مربوط به ربات</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>ping</code>

<i><b>نمايش پينگ ربات</i></b></blockquote>

<blockquote>➔ <code>bot</code>

<i><b>نمايش انلاين بودن ربات</i></b></blockquote>

<blockquote>➔ <code>bot on</code>  
➔ <code>bot off</code>

<i><b>فعال/غیرفعال کردن عملکرد ربات در چت جاری</i></b></blockquote>

<blockquote>➔ <code>bot all on</code>  
➔ <code>bot all off</code>

<i><b>فعال/غیرفعال کردن عملکرد ربات به صورت سراسری در همه چت‌ها</i></b></blockquote>

<blockquote>➔ <code>setalamat (علامت)</code>

<i><b>تنظیم پیشوند برای دستورات (مثل .)</i></b></blockquote>

<blockquote>➔ <code>delalamat (علامت)</code>

<i><b>حذف پیشوند تنظیم‌شده</i></b></blockquote>

<blockquote>➔ <code>kill</code>

<i><b>کیل کردن اضطراری ربات</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")

@client.on(events.NewMessage(pattern=r'^help9$'))
async def show_enemy_help(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    help_text = """
𖤛 <b>راهنمای قابلیت‌های مربوط به سیو</b>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<blockquote>➔ <code>dl (ریپلای) (لينک پيام)</code>

<i><b>سیو کردن مدیا مورد نظر برای دانلود توی پیام های ذخیره شده مانند عکس تایم دار یا ویدیو تایم دار یا در گروه یا چنل محدودیت دار</i></b></blockquote>

<blockquote>➔ <code>dl (ریپلای) (لينک پيام)</code>

<i><b>سیو کردن متن مورد نظر برای کپی توی پیام های ذخیره شده در گروه یا چنل محدودیت دار</i></b></blockquote>

<b><i>╍╍╍╍╍╍╍╍╍╍╍╍</b></i>

<i>Developer : <b>@efuiv</b></i>
<i>Developer2 : <b>@rituv</b></i>

<i>Type help see more details</i>
"""
    await safe_reply(event, help_text, parse_mode="html")
    
@client.on(events.NewMessage(pattern=r'^bot$'))
async def bot_status(event):
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return

    text = "<i>𝘖  𝘕  𝘓  𝘐  𝘕  𝘌  🌱</i>"
    await safe_reply(event, text, parse_mode="html")

    # ------------------------ ADDITIONS: profile + infospam + username ------------------------

# session store: target_chat_id -> session dict
infospam_sessions = {}  # { target_chat_id: { 'spambot_id': int, 'spambot_peer': entity, 'start_msg_id': int, 'deleted_first': bool, 'created_at': ts } }

@client.on(events.NewMessage(pattern=r'^infospam(?:\s+(stop))?$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def infospam_command(event):
    """
    Start or stop an infospam session for the chat where command was issued.
    """
    is_stop = bool(event.pattern_match.group(1))
    target_chat = event.chat_id

    if is_stop:
        if target_chat in infospam_sessions:
            del infospam_sessions[target_chat]
            await safe_reply(event, "<i>✦ infospam stopped for this chat</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        else:
            await safe_reply(event, "<i>✦ No active infospam session for this chat</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return

    # start session
    try:
        spambot_entity = await client.get_entity('spambot')
    except Exception as e:
        await safe_reply(event, f"<i>✦ Error resolving @spambot: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return

    try:
        sent = await client.send_message(spambot_entity, '/start')
        infospam_sessions[target_chat] = {
            'spambot_id': spambot_entity.id,
            'spambot_peer': spambot_entity,
            'start_msg_id': sent.id,
            'deleted_first': False,
            'created_at': datetime.now(iran_timezone).timestamp()
        }
        await safe_reply(event, "<i>✦ Information received from @spambot Successfully</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Error geting info from @spambot: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

# alias spaminfo -> same behavior
@client.on(events.NewMessage(pattern=r'^spaminfo(?:\s+(stop))?$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def spaminfo_command(event):
    # reuse same handler logic by calling infospam_command
    await infospam_command(event)

@client.on(events.NewMessage(chats='spambot'))
async def infospam_forwarder(event):
    """
    Global listener for incoming messages from @spambot.
    For each active infospam session that references this spambot, forward text to the target chat.
    Attempt to delete the initial /start and the first incoming bot message quickly.
    """
    if event.out:
        # ignore messages we sent to spambot (we handle deletion separately)
        return

    forwarded_to = 0
    to_remove_targets = []

    for target_chat, sess in list(infospam_sessions.items()):
        try:
            # forward the media/text to the target chat
            try:
                if event.message and event.message.media:
                    # forward the media as-is to target chat
                    await client.send_file(target_chat, event.message.media, caption=(event.raw_text or None))
                else:
                    text = event.raw_text or (getattr(event.message, 'message', '') or "[No text]")
                    await client.send_message(target_chat, text)
                forwarded_to += 1
            except Exception as e:
                print(f"infospam forward error to {target_chat}: {e}")

            # If the session has not yet cleaned the initial pair, try to delete both messages
            if not sess.get('deleted_first', False):
                spambot_peer = sess.get('spambot_peer')
                start_msg_id = sess.get('start_msg_id')
                try:
                    # attempt deleting our /start
                    if start_msg_id:
                        try:
                            await client.delete_messages(spambot_peer, start_msg_id)
                        except Exception:
                            pass
                    # attempt deleting the bot's reply (the event message)
                    try:
                        await client.delete_messages(spambot_peer, event.message.id)
                    except Exception:
                        pass
                    sess['deleted_first'] = True
                except Exception as e:
                    print(f"infospam deletion attempt error: {e}")
                    sess['deleted_first'] = True

        except Exception as e:
            print(f"infospam_forwarder error for target {target_chat}: {e}")
            try:
                age = datetime.now(iran_timezone).timestamp() - sess.get('created_at', 0)
                if age > 86400:
                    to_remove_targets.append(target_chat)
            except Exception:
                pass

    for t in to_remove_targets:
        infospam_sessions.pop(t, None)

    if forwarded_to:
        print(f"[infospam] forwarded message from spambot to {forwarded_to} chat(s).")

# ---------------- profile / name / bio / username handlers ----------------

@client.on(events.NewMessage(pattern=r'^setname\s+(.+)$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def cmd_set_name(event):
    name = event.pattern_match.group(1).strip()
    if not name:
        await safe_reply(event, "<i>✦ Please provide a name. Example: setname Amir</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    # Attempt update profile (first_name)
    try:
        await client(functions.account.UpdateProfileRequest(first_name=name))
        await safe_reply(event, f"<i>✦ Name updated to: {name}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Failed to update name: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^setbio\s+(.+)$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def cmd_set_bio(event):
    bio = event.pattern_match.group(1).strip()
    try:
        await client(functions.account.UpdateProfileRequest(about=bio))
        await safe_reply(event, "<i>✦ Bio updated successfully</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Failed to update bio: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^setusername\s+@?([A-Za-z0-9_]{5,32})$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def cmd_set_username(event):
    username = event.pattern_match.group(1).strip()
    try:
        await client(functions.account.UpdateUsernameRequest(username=username))
        await safe_reply(event, f"<i>✦ Username updated to: @{username}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except errors.rpcerrorlist.UsernameOccupiedError:
        # common Telethon specific error class
        await safe_reply(event, "already taken", parse_mode="html")
    except Exception as e:
        # try to detect "taken" text in error message
        emsg = str(e).lower()
        if 'taken' in emsg or 'occupied' in emsg or 'username_invalid' in emsg or 'USERNAME' in emsg:
            await safe_reply(event, "already taken", parse_mode="html")
        else:
            await safe_reply(event, f"<i>✦ Failed to set username: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^delusername$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def cmd_del_username(event):
    try:
        # Setting empty username attempts to remove it
        await client(functions.account.UpdateUsernameRequest(username=""))
        await safe_reply(event, "<i>✦ Username removed</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Failed to remove username: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^setprof$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def cmd_set_profile_photo(event):
    # Must be reply to a message with media
    if not event.is_reply:
        await safe_reply(event, "<i>✦ Please reply to a photo or image with the command setprof</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    reply = await event.get_reply_message()
    if not reply.media:
        await safe_reply(event, "<i>✦ Replied message has no media</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return
    # download media to bytes
    try:
        data = await reply.download_media(bytes)
        # upload via BytesIO
        bio = BytesIO(data)
        bio.name = "profile.jpg"
        uploaded = None
        try:
            uploaded = await client.upload_file(bio)
        except Exception:
            # fallback: write to disk then upload
            tmp_path = "/tmp/ataker_profile_photo.jpg"
            with open(tmp_path, "wb") as f:
                f.write(data)
            uploaded = await client.upload_file(tmp_path)
            try:
                os.remove(tmp_path)
            except Exception:
                pass

        # now try to set as profile photo
        try:
            await client(functions.photos.UploadProfilePhotoRequest(file=uploaded))
            await safe_reply(event, "<i>✦ Profile photo set successfully</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        except Exception as e:
            # try high-level helper (if available)
            try:
                # Telethon has a helper upload_profile_photo in some versions
                await client.upload_profile_photo(bio)
                await safe_reply(event, "<i>✦ Profile photo set successfully (helper path)</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            except Exception as ee:
                await safe_reply(event, f"<i>✦ Failed to set profile photo: {e} / {ee}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Error processing replied media: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^cleanprof$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def cmd_clear_profile_photos(event):
    try:
        photos = await client.get_profile_photos('me')
        if not photos:
            await safe_reply(event, "<i>✦ No profile photos to delete</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            return
        # try high level delete_profile_photos if available
        try:
            await client.delete_profile_photos(photos)
            await safe_reply(event, "<i>✦ All profile photos deleted</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            return
        except Exception:
            # fallback: delete one by one using functions.photos.DeletePhotosRequest
            ids = []
            for p in photos:
                # p is a Photo / Message; attempt to extract photo id
                if hasattr(p, 'id'):
                    ids.append(p)
            try:
                # attempt to call delete with the photos list (Telethon wrapper may accept these)
                await client(functions.photos.DeletePhotosRequest(id=photos))
                await safe_reply(event, "<i>✦ All profile photos deleted (fallback)</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            except Exception as e2:
                await safe_reply(event, f"<i>✦ Failed to delete profile photos: {e2}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        await safe_reply(event, f"<i>✦ Error retrieving/deleting profile photos: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

# Note: For some Telethon versions, delete_profile_photos expects Photo objects and upload_profile_photo helper exists.
# We made multiple attempts to be compatible; if you hit an API mismatch, update Telethon or adapt accordingly.

@client.on(events.NewMessage(pattern=r'^kill$'))
async def kill_countdown(event):

    try:
        sender = event.sender_id
    except Exception:
        return

    if not is_owner(sender):
        return

    async def _send_initial(text):
        try:

            return await safe_reply(event, text, parse_mode="html")
        except Exception:

            try:
                return await event.reply(text)
            except Exception:

                return None

    msg = await _send_initial("<i>✦ The attacker will be killed in 10 seconds</i> ᝰ<i> .ᐟ</i>")

    if msg is None:

        for remaining in range(10, 0, -1):
            await asyncio.sleep(1)
            
        try:
            await client.disconnect()
        except Exception:
            pass
        os._exit(0)
        return

    try:
        for remaining in range(10, 0, -1):
            text = f"<i>✦ The attacker will be killed in {remaining} seconds</i> ᝰ<i> .ᐟ</i>"
            try:
                
                await msg.edit(text, parse_mode="html")
            except Exception:

                try:
                    await event.reply(text)
                except Exception:
                    pass
            await asyncio.sleep(1)

        try:
            await msg.edit("<i>✦ The attacker was successfully killed</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        except Exception:
            try:
                await event.reply("<i>✦ The attacker was successfully killed</i> ᝰ<i> .ᐟ</i>")
            except Exception:
                pass

    except Exception:

        pass

    try:
        await client.disconnect()
    except Exception:
        pass

    os._exit(0)

@client.on(events.NewMessage(pattern=r'^dl(?:\s+(.+))?$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def cmd_dl(event):
    """dl: reply-to-media OR dl <message_link> -> fully download & re-upload media to Saved Messages"""
    try:
        # حذف دستور
        try:
            await event.delete()
        except Exception:
            pass

        link = event.pattern_match.group(1)

        async def save_media_message(msg):
            """Download media fully, reupload to Saved Messages"""
            if not msg.media:
                await client.send_message(event.chat_id, "<i>✦ The message has no media</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                return

            # دانلود فایل
            downloaded_path = await client.download_media(msg.media)
            if not downloaded_path:
                await client.send_message(event.chat_id, "<i>✦ Failed to download media</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                return

            # آپلود به پیام‌های ذخیره‌شده (Saved Messages)
            sent = await client.send_file('me', downloaded_path, caption=(msg.text or None))

            try:
                await client.send_message('me', "", reply_to=sent.id)
            except Exception:
                pass

            # حذف فایل لوکال بعد از آپلود
            import os
            try:
                os.remove(downloaded_path)
            except Exception:
                pass

        # حالت ریپلای
        if event.is_reply:
            reply = await event.get_reply_message()
            await save_media_message(reply)
            return

        # حالت لینک
        if link:
            chat_id, message_id = await parse_message_link(link.strip())
            if not chat_id or not message_id:
                await client.send_message(event.chat_id, "<i>✦ Invalid link</i>", parse_mode="html")
                return
            msgs = await client.get_messages(chat_id, ids=message_id)
            msg = msgs[0] if isinstance(msgs, (list, tuple)) else msgs
            await save_media_message(msg)
            return

        # اگر نه لینک و نه ریپلای
        await client.send_message(event.chat_id, "<i>✦ To use DL, reply to a media message or send a link</i>", parse_mode="html")

    except Exception as e:
        await client.send_message(event.chat_id, f"<i>✦ error: {e}</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^copy(?:\s+(.+))?$', func=lambda e: is_admin(e.sender_id) and require_bot_active(e)))
async def cmd_copy(event):
    """copy: reply-to-text OR copy <message_link> -> copy text to Saved Messages and delete the command message"""
    try:
        # حذف سریع فرمان
        try:
            await event.delete()
        except Exception:
            pass

        link = event.pattern_match.group(1)

        # حالت ریپلای
        if event.is_reply:
            reply = await event.get_reply_message()
            text = (reply.text or getattr(reply, 'message', None) or "")
            if not text:
                await client.send_message(event.chat_id, "<i>✦ The replied message has no text</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                return
            sent = await client.send_message('me', text)
            # زیرِ پیامِ سیو شده بنویس (reply_to به پیام ذخیره‌شده)
            try:
                await client.send_message('me', "", reply_to=sent.id)
            except Exception:
                pass
            return

        # حالت لینک
        if link:
            chat_id, message_id = await parse_message_link(link.strip())
            if not chat_id or not message_id:
                await client.send_message(event.chat_id, "<i>✦ The link is invalid</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                return
            try:
                msgs = await client.get_messages(chat_id, ids=message_id)
                if not msgs:
                    await client.send_message(event.chat_id, "<i>✦ Message not found</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                    return
                target_msg = msgs[0] if isinstance(msgs, (list, tuple)) else msgs
                text = (target_msg.text or getattr(target_msg, 'message', None) or "")
                if not text:
                    await client.send_message(event.chat_id, "<i>✦ That message has no text</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
                    return
                sent = await client.send_message('me', text)
                try:
                    await client.send_message('me', "The text has been saved :D", reply_to=sent.id)
                except Exception:
                    pass
            except Exception as e:
                await client.send_message(event.chat_id, f"<i>✦ error: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
            return

        # اگر نه ریپلای و نه لینک
        await client.send_message(event.chat_id, "<i>✦ To use copy, you must reply to a text message or send a link to the message</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception as e:
        try:
            await client.send_message(event.chat_id, f"<i>✦ error: {e}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        except:
            pass
# <<< پایان کد

# Typing Action Feature
typing_action_enabled = False

# ──────────────── Typing Action (on/off) + 24/7 Keep-Online ────────────────
from telethon import functions
import asyncio

typing_action_enabled = False
_keep_online_task = None

@client.on(events.NewMessage(pattern=r'^typing (on|off)$'))
async def toggle_typing_action(event):
    """فعال/غیرفعال کردن حالت تایپینگ در همه چت‌ها"""
    global typing_action_enabled
    try:
        if not is_admin(event.sender_id):
            return
        cmd = event.pattern_match.group(1)
        typing_action_enabled = (cmd == 'on')
        status = "on" if typing_action_enabled else "off"
        await safe_reply(event, f"<i>✦ Typing Is Now {status}</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    except Exception:
        return  # سکوت در هر خطا

async def simulate_typing(chat_id):
    """ارسال اکشن تایپینگ در چت مشخص — حتی اگر اجازه ارسال نداشته باشد"""
    try:
        async with client.action(chat_id, 'typing'):
            await asyncio.sleep(9)
    except Exception:
        # اگر نتونست در این چت بزنه، سکوت کن ولی عملکرد بقیه ادامه پیدا کنه
        pass

@client.on(events.NewMessage)
async def handle_typing_action(event):
    """هر پیام جدید از هرکس در هرجا → اکشن تایپینگ ۹ ثانیه‌ای"""
    try:
        if not typing_action_enabled:
            return

        # برای اطمینان از فعال شدن در همه چت‌ها
        chat_id = getattr(event, "chat_id", None)
        if not chat_id:
            return

        # اکشن تایپینگ را در تسک جدا اجرا کن تا بقیه جاها قفل نشوند
        asyncio.create_task(simulate_typing(chat_id))

    except Exception:
        # سکوت در هر خطا — جلوی توقف کل هندلر را می‌گیرد
        pass

async def keep_online():
    """حفظ آنلاین بودن مداوم اکانت"""
    while True:
        try:
            await client(functions.account.UpdateStatusRequest(offline=False))
        except Exception:
            # در صورت هر خطا سکوت کن
            pass
        await asyncio.sleep(20)

# اجرای حلقه‌ی دائمی آنلاین‌ماندن
try:
    _keep_online_task = asyncio.get_event_loop().create_task(keep_online())
except Exception:
    @client.on(events.Raw())
    async def start_keep_online_on_connect(event):
        global _keep_online_task
        try:
            if not _keep_online_task or _keep_online_task.done():
                _keep_online_task = asyncio.get_event_loop().create_task(keep_online())
        except Exception:
            pass
# ───────────────────────────────────────────────────────────────────────────
# =====================================
# 🔹 Global Group Save / Delete / Get
# =====================================
saved_group_id = None  # stored group chat id

async def parse_chat_id(chat_input):
    """Parse numeric chat ID only (no links)."""
    import re
    if not chat_input:
        return None
    chat_input = chat_input.strip()
    if re.match(r'^-?\d+$', chat_input):
        try:
            return int(chat_input)
        except Exception:
            return None
    return None

@client.on(events.NewMessage(pattern=r'^setgp(?:\s+(.+))?$'))
async def set_group_id(event):
    """Save a numeric group id for start command."""
    global saved_group_id
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    arg = event.pattern_match.group(1)
    if not arg:
        await safe_reply(event, "<i>✦ Please provide a numeric group ID (example: -1001234567890)</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return

    chat_id = await parse_chat_id(arg.strip())
    if chat_id is None:
        await safe_reply(event, "<i>✦ Invalid ID. Only numeric IDs allowed (e.g., -1001234567890)</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return

    if not str(chat_id).startswith('-'):
        await safe_reply(event, "<i>✦ Group ID must start with '-' (example: -100...)</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        return

    saved_group_id = chat_id
    await safe_reply(event, f"<i>✦ Group ID Is Now Set In Chat :<code>{chat_id}</code></i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^delgp$'))
async def delete_group_id(event):
    """Remove saved group id."""
    global saved_group_id
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    saved_group_id = None
    await safe_reply(event, "<i>✦ Group Set Is Now Off</i> ᝰ<i> .ᐟ</i>", parse_mode="html")

@client.on(events.NewMessage(pattern=r'^gpid(?:\s+(.+))?$'))
async def get_group_id(event):
    """Show current chat id or parse numeric input."""
    if not is_admin(event.sender_id):
        return
    if not require_bot_active(event):
        return
    arg = event.pattern_match.group(1)
    if not arg:
        await safe_reply(event, f"<i>✦ Group ID of this chat: <code>{event.chat_id}</code></i> ᝰ<i> .ᐟ</i>", parse_mode="html")
    else:
        chat_id = await parse_chat_id(arg.strip())
        if chat_id is None:
            await safe_reply(event, "<i>✦ Invalid input. Only numeric IDs accepted</i> ᝰ<i> .ᐟ</i>", parse_mode="html")
        else:
            await safe_reply(event, f"<i>✦ Parsed Group ID: <b>{chat_id}</b></i>", parse_mode="html")

# ====================================

async def shutdown():
    global anti_login_task, timer_task
    if anti_login_task and not anti_login_task.done():
        anti_login_task.cancel()
    if timer_task and not timer_task.done():
        timer_task.cancel()
    await client.disconnect()
    print("Bot shutdown completed...!", parse_mode="html")

async def main():
    await client.start(phone=PHONE_NUMBER)
    print("[+] Bot Started Successfully!")
    await client.run_until_disconnected()

if __name__ == "__main__":
    try:
        with client:
            client.loop.run_until_complete(main())
    except KeyboardInterrupt:
        client.loop.run_until_complete(shutdown())
