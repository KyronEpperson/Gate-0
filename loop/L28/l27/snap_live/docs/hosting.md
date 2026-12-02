# Gate 0을 링크로 열 수 있게 올리기

확인한 날짜: 2026-11-12. ⚠️ 표시는 직접 눌러서 확인하지 못한 부분이야.

---

## 한 줄 요약

- **오늘 바로 친구한테 보여주기:** Netlify Drop (폴더 끌어다 놓으면 끝)
- **계속 쓸 진짜 주소:** Cloudflare Pages (무료, 방문자 많아도 안 멈춤) ← **추천**
- GitHub Pages는 코딩 도구(git)를 써야 해서 지금은 패스.

---

## 세 가지 비교

| | Netlify Drop | Cloudflare Pages | GitHub Pages |
|---|---|---|---|
| 올리는 법 | 폴더를 웹페이지에 끌어다 놓기 | 폴더를 끌어다 놓기 (가입 필요) | git으로 올리기 |
| 계정 | 처음엔 없이도 됨, 계속 쓰려면 가입해서 "Claim" | 필요 | 필요 |
| 무료 한도 | 한 달 300 크레딧. 사이트 업데이트 1번 = 15 크레딧, 1GB 전송 = 20 크레딧 | 전송량·방문 무제한, 한 달 500번 배포 | 한 달 100GB (권장 한도) |
| 한도 넘으면 | **다음 달까지 사이트가 멈춤** | 해당 없음 | 연락 올 수 있음 |
| 기타 | 제일 쉬움 | 끌어다 놓기는 파일 1,000개, 파일당 25MB까지 | 무료는 공개 저장소만. "온라인 사업용 무료 호스팅"으로는 쓰지 말라고 되어 있음 |
| 주소 모양 | `이름.netlify.app` | `이름.pages.dev` | `아이디.github.io` |

출처 (2026-11-12 확인):
- Netlify 크레딧 요금제: https://www.netlify.com/blog/new-pricing-credits/ , 크레딧 계산과 멈춤 규칙: https://netli.fyi/blog/netlify-free-plan-limits-2026 (2026-07-03, Netlify 문서 기준으로 정리한 글)
- Netlify Drop 업데이트 (2026-07-27): https://www.netlify.com/changelog/2026-07-27-netlify-drop-refresh/
- Cloudflare Pages 무료 한도: https://pages.cloudflare.com/ , https://developers.cloudflare.com/pages/platform/limits/
- Cloudflare 끌어다 놓기: https://developers.cloudflare.com/pages/get-started/direct-upload/
- GitHub Pages 한도: https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits

**Netlify를 오래 쓰면 생기는 일:** 업데이트를 20번 하면 300 크레딧이 다 끝나 (20 × 15). 그러면 사이트가 다음 달까지 안 열려. 고칠 게 많은 지금 단계엔 불안해서 Cloudflare를 추천해.

---

## 준비물 (내가 해줄 부분)

1. 폴더 하나 (`site/`) 안에 `index.html` 이 들어 있어야 해.
2. 지금 빌드 결과(`dist/index.html`)는 다른 곳에 끼워 넣는 "조각"이라서, 단독 사이트로 올리려면 앞뒤 포장(문서 시작 줄, 한글 설정, 휴대폰 화면 맞춤 설정)을 붙여야 해. 이건 내가 빌드에 추가해서 `site/` 폴더를 만들어줄게. (QUESTIONS.md "Contract requests" 참고)

---

## Cloudflare Pages로 올리기 (추천)

1. dash.cloudflare.com 에 들어가서 **Sign up** 으로 가입해.
2. 메일함에서 확인 메일을 눌러.
3. 왼쪽 메뉴에서 **Workers & Pages** 를 눌러.
4. **Create application** 을 눌러.
5. ⚠️ **Pages** 탭에서 **Get started → Drag and drop your files** 를 골라. (메뉴 이름은 조금 다를 수 있어)
6. 프로젝트 이름에 `gate0` 처럼 영어 소문자로 적어. 이게 주소가 돼: `gate0.pages.dev`
7. `site` 폴더를 통째로 끌어다 놓아.
8. **Deploy site** 를 눌러.
9. 끝나면 나오는 주소를 휴대폰에서 열어봐.
10. 고칠 때: 같은 프로젝트에서 **Create a new deployment** 를 누르고 새 `site` 폴더를 다시 끌어다 놓으면 돼. 주소는 그대로야.

## Netlify Drop으로 올리기 (오늘 바로 보여주기용)

1. app.netlify.com/drop 에 들어가.
2. `site` 폴더를 화면 가운데에 끌어다 놓아.
3. 몇 초 뒤 나오는 주소를 열어봐.
4. 계속 쓰고 싶으면 화면에 나오는 안내대로 가입해서 **Claim** 해. 안 하면 ⚠️ 언젠가 사라져 (얼마 뒤인지는 공식 안내에 없음).

---

## 휴대폰 "홈 화면에 추가"

지금도 바로 할 수 있어 (Stage 4 전에도):

- **아이폰 (Safari):** 주소 열기 → 아래 공유 버튼(네모에 화살표) → **홈 화면에 추가**
- **안드로이드 (Chrome):** 주소 열기 → 오른쪽 위 ⋮ → **홈 화면에 추가** (또는 "앱 설치")

알아둘 것:
- 기록은 그 휴대폰의 그 브라우저 안에만 저장돼. ⚠️ 아이폰은 Safari에서 쓴 기록과 홈 화면 아이콘으로 연 기록이 **따로** 저장될 수 있어. 친구들한테는 "홈 화면에 추가해서 그걸로 열어줘"라고 하나로 안내하는 게 좋아.
- 캐시 지우기, 기기 변경 = 기록 사라짐 (이미 알고 있는 한계).

---

## Stage 4에서 추가할 PWA 조각 (지금은 안 만듦)

1. **manifest.webmanifest** — 앱 이름(Gate 0), 짧은 이름, 시작 주소, `display: standalone`(주소창 없이 열기), 배경색 `#1B1A3A`, 테마색.
2. **아이콘** — 192×192, 512×512 PNG, 그리고 안드로이드용 "maskable" 512 하나, 아이폰용 `apple-touch-icon` 180×180. 그림은 네가 주는 이미지로.
3. **서비스 워커** — 한 번 연 뒤 인터넷이 약해도 열리게 파일을 저장해두는 작은 스크립트. 업데이트할 때 옛날 버전이 남지 않게 버전 번호를 붙여야 해.
4. 위 세 개는 `site/` 폴더에 같이 들어가. Cloudflare·Netlify 둘 다 그대로 동작해.

## Mailchimp와의 관계

- Cloudflare Pages / Netlify에 올리면 Mailchimp 신청 기능이 정상적으로 동작해야 해. ⚠️ 진짜 계정으로는 아직 테스트 못 했어.
- ⚠️ Claude 안에서 미리보기로 열면 보안 규칙 때문에 Mailchimp 신청이 막힐 수 있어. 그때도 앱은 멈추지 않고 그냥 넘어가.
