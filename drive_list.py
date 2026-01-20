import os
from google.oauth2 import service_account
from googleapiclient.discovery import build

# 범위 설정 (읽기 전용)
SCOPES = ['https://www.googleapis.com/auth/drive.metadata.readonly']
SERVICE_ACCOUNT_FILE = 'service_account.json'

def main():
    creds = None
    if not os.path.exists(SERVICE_ACCOUNT_FILE):
        print(f"오류: {SERVICE_ACCOUNT_FILE} 파일을 찾을 수 없습니다.")
        return

    try:
        # 서비스 계정 인증
        creds = service_account.Credentials.from_service_account_file(
            SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    except Exception as e:
        print(f"인증 파일 로드 중 오류 발생: {e}")
        return

    try:
        # 드라이브 API 서비스 생성
        service = build('drive', 'v3', credentials=creds)

        # 파일 목록 조회
        print("구글 드라이브 파일 목록을 조회합니다...")
        results = service.files().list(
            pageSize=10, fields="nextPageToken, files(id, name)").execute()
        items = results.get('files', [])

        if not items:
            print('파일이 없습니다.')
            print('팁: 서비스 계정 이메일로 접근하려는 폴더나 파일을 공유해야 합니다.')
            if hasattr(creds, 'service_account_email'):
                print(f'서비스 계정 이메일: {creds.service_account_email}')
        else:
            print('파일 목록:')
            for item in items:
                print(f"{item['name']} ({item['id']})")

    except Exception as e:
        print(f"API 호출 중 오류 발생: {e}")

if __name__ == '__main__':
    main()
