import os
import io
import gpxpy
import gpxpy.gpx
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

# 설정
SCOPES = ['https://www.googleapis.com/auth/drive.readonly']
SERVICE_ACCOUNT_FILE = 'service_account.json'

def main():
    # 1. 인증 및 서비스 생성
    if not os.path.exists(SERVICE_ACCOUNT_FILE):
        print(f"오류: {SERVICE_ACCOUNT_FILE} 파일을 찾을 수 없습니다.")
        return

    try:
        creds = service_account.Credentials.from_service_account_file(
            SERVICE_ACCOUNT_FILE, scopes=SCOPES)
        service = build('drive', 'v3', credentials=creds)
    except Exception as e:
        print(f"인증 오류: {e}")
        return

    try:
        # 2. 최신 Zepp*.gpx 파일 검색
        print("최신 Zepp GPX 파일을 검색합니다...")
        query = "name contains 'Zepp' and name contains '.gpx' and trashed = false"
        results = service.files().list(
            q=query,
            orderBy='createdTime desc',
            pageSize=1,
            fields="files(id, name, createdTime)").execute()
        items = results.get('files', [])

        if not items:
            print('Zepp GPX 파일을 찾을 수 없습니다.')
            return

        target_file = items[0]
        file_id = target_file['id']
        file_name = target_file['name']
        print(f"발견된 최신 파일: {file_name} ({target_file['createdTime']})")

        # 3. 파일 다운로드 (메모리로)
        print("파일 다운로드 중...")
        request = service.files().get_media(fileId=file_id)
        fh = io.BytesIO()
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while done is False:
            status, done = downloader.next_chunk()
            # print(f"Download {int(status.progress() * 100)}%.")

        fh.seek(0)
        gpx_content = fh.read().decode('utf-8')

        # 4. GPX 파싱
        print("GPX 데이터 파싱 중...")
        gpx = gpxpy.parse(gpx_content)

        print("-" * 30)
        print(f"트랙 이름: {gpx.tracks[0].name if gpx.tracks else 'N/A'}")
        
        total_points = 0
        non_zero_cad_count = 0
        max_cad = 0
        
        print("\n[전체 데이터 스캔 중...]")
        for track in gpx.tracks:
            for segment in track.segments:
                for point in segment.points:
                    total_points += 1
                    for ext in point.extensions:
                        # 자식 노드 순회
                        for child in ext:
                            if 'cad' in child.tag:
                                try:
                                    val = float(child.text)
                                    if val > 0:
                                        non_zero_cad_count += 1
                                        max_cad = max(max_cad, val)
                                except: pass
        
        print(f"총 포인트 수: {total_points}")
        print(f"케이던스 > 0 인 포인트 수: {non_zero_cad_count}")
        print(f"최고 케이던스: {max_cad}")
        
        if non_zero_cad_count == 0:
            print("결과: 파일 내 모든 케이던스 값이 0입니다.")
        else:
            print("결과: 유효한 케이던스 데이터가 존재합니다.")

        print("-" * 30)

    except Exception as e:
        print(f"오류 발생: {e}")

if __name__ == '__main__':
    main()
