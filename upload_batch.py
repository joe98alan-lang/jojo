import sys, json
sys.path.insert(0, 'C:/Users/youssef/yt_automation')
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from google.auth.transport.requests import Request
from googleapiclient.http import MediaFileUpload
from pathlib import Path

# Load token and create service
with open('token.json') as f:
    token = json.load(f)

creds = Credentials(
    token=token.get('access_token'),
    refresh_token=token.get('refresh_token'),
    token_uri=token.get('token_uri'),
    client_id=token.get('client_id'),
    client_secret=token.get('client_secret'),
    scopes=token.get('scopes')
)

if not creds.valid:
    creds.refresh(Request())
    print('Refreshed token')

youtube = build('youtube', 'v3', credentials=creds)
print('YouTube service OK - Channel:', 
      youtube.channels().list(part='snippet', mine=True).execute()['items'][0]['snippet']['title'])

# Find PASS videos
OUT = Path('output')
finals = []
for g in OUT.glob('*_final.gate.json'):
    with open(g) as f:
        gate = json.load(f)
    if gate.get('verdict') == 'PASS':
        video_name = g.name.replace('.gate.json', '')
        video_path = OUT / video_name
        if video_path.exists():
            meta_path = OUT / (video_name + '.meta.json')
            title = video_name.replace('_final', '').replace('_', ' ')
            if meta_path.exists():
                with open(meta_path) as f:
                    meta = json.load(f)
                title = meta.get('title', title)
            finals.append((video_path, title, gate))

print(f'Found {len(finals)} videos ready to upload:')
for path, title, gate in finals:
    print(f'  {title[:60]}')
    print(f'    Score: {gate.get("score")}, Hook: {gate.get("hook_score")}')

# Upload each
for path, title, gate in finals:
    print(f'\nUploading: {title[:60]}...')
    try:
        # Build description from meta
        desc = f"{title}\n\n"
        meta_path = OUT / (path.name.replace('.mp4', '.meta.json'))
        if meta_path.exists():
            with open(meta_path) as f:
                meta = json.load(f)
            if meta.get('script'):
                # Add first few script lines as description
                script_lines = meta['script'][:3]
                for line in script_lines:
                    desc += f"{line.get('text', '')}\n"
        
        tags = ['finance', 'business', 'money', 'side hustle', 'investing']
        
        body = {
            'snippet': {
                'title': title[:100],
                'description': desc[:5000],
                'tags': tags,
                'categoryId': '22'
            },
            'status': {
                'privacyStatus': 'public',
                'selfDeclaredMadeForKids': False
            }
        }
        
        media = MediaFileUpload(str(path), chunksize=-1, resumable=True)
        request = youtube.videos().insert(
            part=','.join(body.keys()),
            body=body,
            media_body=media
        )
        
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f'  Progress: {int(status.progress() * 100)}%')
        
        video_id = response['id']
        print(f'  SUCCESS! Video ID: {video_id}')
        print(f'  URL: https://youtu.be/{video_id}')
        
        # Save upload record
        upload_record = {
            'id': video_id,
            'title': title,
            'file': str(path),
            'time': datetime.datetime.now().isoformat(),
            'platform': 'youtube'
        }
        uploads_file = OUT / '.uploads.json'
        if uploads_file.exists():
            with open(uploads_file) as f:
                uploads = json.load(f)
        else:
            uploads = []
        uploads.append(upload_record)
        with open(uploads_file, 'w') as f:
            json.dump(uploads, f, indent=2)
            
    except Exception as e:
        print(f'  FAILED: {e}')

print('\nDone!')