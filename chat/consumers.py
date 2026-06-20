import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth.models import User
from .models import Message

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.other_username = self.scope['url_route']['kwargs']['username']
        self.user = self.scope['user']

        if self.user.is_anonymous:
            await self.close()
            return

        try:
            other_user = await database_sync_to_async(User.objects.get)(username=self.other_username)
        except User.DoesNotExist:
            await self.close()
            return

        if other_user == self.user:
            await self.close()
            return

        user_ids = sorted([self.user.id, other_user.id])
        self.room_group_name = f"chat_{user_ids[0]}_{user_ids[1]}"
        self.other_user = other_user

        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.channel_layer.group_add('online_users', self.channel_name)

        await self.accept()

        await self.channel_layer.group_send('online_users', {
            'type': 'user_online',
            'username': self.user.username,
        })

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

        await self.channel_layer.group_send('online_users', {
            'type': 'user_offline',
            'username': self.user.username,
        })
        await self.channel_layer.group_discard('online_users', self.channel_name)

    async def receive(self, text_data):
        data = json.loads(text_data)

        if data.get('type') == 'typing':
            await self.channel_layer.group_send(self.room_group_name, {
                'type': 'user_typing',
                'username': self.user.username,
            })
            return

        message_content = data.get('message', '').strip()
        if not message_content:
            return

        msg = await database_sync_to_async(Message.objects.create)(
            sender=self.user,
            receiver=self.other_user,
            content=message_content
        )

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'chat_message',
                'message': message_content,
                'sender': self.user.username,
                'sender_id': self.user.id,
                'msg_id': msg.id,
                'timestamp': str(msg.timestamp),
            }
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            'type': 'chat_message',
            'message': event['message'],
            'sender': event['sender'],
            'sender_id': event['sender_id'],
            'msg_id': event['msg_id'],
            'timestamp': event['timestamp'],
        }))

    async def user_typing(self, event):
        if event['username'] != self.user.username:
            await self.send(text_data=json.dumps({
                'type': 'user_typing',
                'username': event['username'],
            }))

    async def user_online(self, event):
        if event['username'] != self.user.username:
            await self.send(text_data=json.dumps({
                'type': 'user_online',
                'username': event['username'],
            }))

    async def user_offline(self, event):
        if event['username'] != self.user.username:
            await self.send(text_data=json.dumps({
                'type': 'user_offline',
                'username': event['username'],
            }))


class OnlineStatusConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope['user']

        if self.user.is_anonymous:
            await self.close()
            return

        await self.channel_layer.group_add('online_users', self.channel_name)
        await self.accept()

        await self.channel_layer.group_send('online_users', {
            'type': 'user_online',
            'username': self.user.username,
        })

    async def disconnect(self, close_code):
        await self.channel_layer.group_send('online_users', {
            'type': 'user_offline',
            'username': self.user.username,
        })
        await self.channel_layer.group_discard('online_users', self.channel_name)

    async def receive(self, text_data):
        pass

    async def user_online(self, event):
        if event['username'] != self.user.username:
            await self.send(text_data=json.dumps({
                'type': 'user_online',
                'username': event['username'],
            }))

    async def user_offline(self, event):
        if event['username'] != self.user.username:
            await self.send(text_data=json.dumps({
                'type': 'user_offline',
                'username': event['username'],
            }))
