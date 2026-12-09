# 클사무관의 문명 지도 — 대한민국 헥스 지도

게임 '문명'처럼 대한민국을 폭 4km 육각형 7,400여 칸으로 나눠 지형·인구·고령화·출산율·재정자립도 등을 한 장에 보는 지도.

- 지형·환경: AWS Terrain Tiles(고도), ESA WorldCover 2021(토지피복), WorldClim 2.1(기온·강수), WorldPop(인구 분포), OpenStreetMap(하천)
- 통계: 국가데이터처 KOSIS — 같은 레포의 라이프 인덱스 수집 데이터(`data/data.json`) 재사용
- 데이터 빌드: `hexmap/scripts/build.py` (GitHub Actions `build-hexmap` 워크플로가 실행해 `hexmap/data/map.json` 갱신)

개인 실험 프로젝트이며 어떤 기관의 공식 입장도 아닙니다.

Lloyd's Balcony Lab · with claude · GitHub(@lloydknam)
