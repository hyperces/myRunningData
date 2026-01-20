import os
import io
import gpxpy
import gpxpy.gpx
import pandas as pd
import datetime
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

# 설정
SCOPES = ['https://www.googleapis.com/auth/drive.readonly']
SERVICE_ACCOUNT_FILE = 'service_account.json'
OUTPUT_FILE = 'running_report_v3.xlsx'

def get_drive_service():
    if not os.path.exists(SERVICE_ACCOUNT_FILE):
        print(f"오류: {SERVICE_ACCOUNT_FILE} 파일을 찾을 수 없습니다.")
        return None
    try:
        creds = service_account.Credentials.from_service_account_file(
            SERVICE_ACCOUNT_FILE, scopes=SCOPES)
        return build('drive', 'v3', credentials=creds)
    except Exception as e:
        print(f"인증 오류: {e}")
        return None

def download_latest_gpx(service):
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
        return None, None

    target_file = items[0]
    print(f"발견된 최신 파일: {target_file['name']} ({target_file['createdTime']})")

    request = service.files().get_media(fileId=target_file['id'])
    fh = io.BytesIO()
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while done is False:
        status, done = downloader.next_chunk()
    
    fh.seek(0)
    return fh.read().decode('utf-8'), target_file['name']

def parse_gpx_data(gpx_content):
    gpx = gpxpy.parse(gpx_content)
    
    # 기본 데이터 포인트 추출
    points_data = []
    
    # 통계 변수 초기화
    hr_list = []
    cad_list = []
    
    for track in gpx.tracks:
        for segment in track.segments:
            for point in segment.points:
                # 확장 데이터 파싱 (심박수, 케이던스)
                hr = None
                cad = None
                
                # Zepp/Amazfit GPX 확장 태그 확인
                for ext in point.extensions:
                    if 'TrackPointExtension' in ext.tag:
                        for child in ext:
                            if 'hr' in child.tag:
                                try: hr = float(child.text) # float으로 변환 후 처리
                                except: pass
                            elif 'cad' in child.tag: # cad 또는 cadence
                                try: cad = float(child.text)
                                except: pass
                
                # int로 변환 (소수점 제거)
                if hr is not None: hr = int(hr)
                if cad is not None: cad = int(cad) * 2 # 양발 케이던스로 변환
                
                if hr: hr_list.append(hr)
                if cad: cad_list.append(cad)
                
                points_data.append({
                    'time': point.time,
                    'latitude': point.latitude,
                    'longitude': point.longitude,
                    'elevation': point.elevation,
                    'hr': hr,
                    'cadence': cad
                })

    df = pd.DataFrame(points_data)
    
    # 시간대가 UTC일 경우 한국 시간으로 변환 (KST = UTC+9)
    if not df.empty and df['time'].dt.tz is not None:
         df['time'] = df['time'].dt.tz_convert('Asia/Seoul')
    elif not df.empty:
         df['time'] = df['time'].dt.tz_localize('UTC').dt.tz_convert('Asia/Seoul')

    # 날짜 추출
    run_date = df['time'].iloc[0].strftime('%Y-%m-%d') if not df.empty else "N/A"

    # Excel 저장을 위해 시간대 정보 제거 (timezone-naive)
    if not df.empty:
        df['time'] = df['time'].dt.tz_localize(None)

    # 이동 데이터 계산 using gpxpy utility
    moving_data = gpx.get_moving_data()
    total_time_sec = moving_data.moving_time # 이동 시간 (초)
    distance_m = moving_data.moving_distance # 이동 거리 (미터)
    
    # 페이스 계산 (분/km)
    # 속도 (m/s) -> 페이스 (min/km)
    # 페이스 = 1000 / (speed_m_s * 60) -> 분
    # 평균 페이스
    avg_speed_mps = distance_m / total_time_sec if total_time_sec > 0 else 0
    avg_pace_sec_km = (1000 / avg_speed_mps) if avg_speed_mps > 0 else 0
    
    # 최고 페이스 (최고 속도 기반)
    # gpx.get_moving_data()는 max_speed도 제공함
    max_speed_mps = moving_data.max_speed
    best_pace_sec_km = (1000 / max_speed_mps) if max_speed_mps > 0 else 0
    
    # 최저 페이스는 걷거나 멈춘 경우일 수 있어서 통계적으로 모호하지만
    # 포인트 간 속도 계산하여 하위 5% 등을 제외한 느린 속도를 잡거나 해야 함.
    # 여기서는 단순하게 전체 평균으로 대체하거나, 포인트별 속도 계산 후 산출
    
    # 포인트별 속도/페이스 계산
    df['speed_mps'] = 0.0
    # 거리 차이와 시간 차이로 속도 계산
    # gpxpy는 포인트 객체에 speed 속성이 없으므로 직접 계산하거나 
    # segment.points iteration시 point.speed가 있는지 확인 (extensions speed)
    
    # 간편함을 위해 gpxpy 통계 활용하고 심박/케이던스는 리스트 통계 활용
    
    # 통계 요약 딕셔너리 생성
    stats = {
        '날짜': run_date,
        '총 시간': str(datetime.timedelta(seconds=int(total_time_sec))),
        '거리 (km)': round(distance_m / 1000, 2),
        '평균 페이스': format_pace(avg_pace_sec_km),
        '최고 페이스': format_pace(best_pace_sec_km),
        '평균 심박수': round(sum(hr_list)/len(hr_list)) if hr_list else 0,
        '최고 심박수': max(hr_list) if hr_list else 0,
        '최저 심박수': min(hr_list) if hr_list else 0,
        '평균 케이던스': round(sum(cad_list)/len(cad_list)) if cad_list else 0,
        '최고 케이던스': max(cad_list) if cad_list else 0,
        '최저 케이던스': min(cad_list) if cad_list else 0
    }
    
    # 최저 페이스(가장 느린 속도) 계산을 위해 DataFrame 활용
    # 단순화를 위해 생략 혹은 전체 시간/거리 로직만 사용
    
    return stats, df

def format_pace(seconds_per_km):
    if seconds_per_km == 0 or seconds_per_km > 3600: # 1시간 이상 걸리면 걷기/휴식으로 간주
        return "-"
    minutes = int(seconds_per_km // 60)
    seconds = int(seconds_per_km % 60)
    return f"{minutes}'{seconds:02d}\""

def main():
    service = get_drive_service()
    if not service: return

    gpx_content, filename = download_latest_gpx(service)
    if not gpx_content: return
    
    print("데이터 분석 중...")
    try:
        stats, df = parse_gpx_data(gpx_content)
        
        # 엑셀 저장
        print(f"엑셀 파일 생성 중: {OUTPUT_FILE}")
        with pd.ExcelWriter(OUTPUT_FILE, engine='openpyxl') as writer:
            # 요약 시트
            summary_df = pd.DataFrame([stats])
            summary_df.to_excel(writer, sheet_name='Summary', index=False)
            
            # 상세 데이터 시트
            df.to_excel(writer, sheet_name='Detail Data', index=False)
            
        print("완료! 파일이 생성되었습니다.")
        print("-" * 30)
        print(summary_df.T) # 터미널에 요약 출력
        
    except Exception as e:
        print(f"분석 중 오류 발생: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    main()
