<div align="center">
  <img src="../assets/logo.svg" width="84" height="84" alt="agx logo" />
  <br/>
  <strong>agx</strong> · <strong>Antigravity 및 Gemini 쿼터 2배 확장 (2× Quota)</strong>
  <p>독립된 Gemini 웹 에이전트 풀(<code>4 Carbon · Deep Think</code>)을 Antigravity Subagent MCP, Tailscale 공인 보안 MCP, Vertex AI 게이트웨이 및 풀스크린 TUI로 연결합니다.</p>
  <p>
    <a href="../README.md">English</a> ·
    <a href="README.zh-CN.md">简体中文</a> ·
    <a href="README.zh-TW.md">繁體中文</a> ·
    <a href="README.ja.md">日本語</a> ·
    <a href="README.ko.md"><strong>한국어</strong></a> ·
    <a href="README.es.md">Español</a> ·
    <a href="README.fr.md">Français</a> ·
    <a href="README.de.md">Deutsch</a>
  </p>
</div>

---

> [!TIP]
> **AI 원클릭 자동 설정** — 아래 프롬프트를 **Antigravity, Claude Code, Cursor 또는 Codex**에 붙여넣으면 설치, 로그인, MCP 마운트, Tailscale 보안 연결까지 한 번에 완료됩니다:

```text
Antigravity / Gemini 쿼터를 2배로 활용할 수 있도록 내 컴퓨터에 agx를 자동 설정해 주세요(브라우저 cURL 복사 및 Tailscale 승인 링크 클릭 시에만 일시 중지):

1. agx 저장소에서 `./install.sh`를 실행하고 `agx --help`를 확인합니다.
2. `agx login`을 실행합니다(macOS/Linux에서는 로컬 Chrome의 `.google.com` 로그인 세션을 자동 감지하고 만료 시 자동 갱신을 활성화하며, 필요한 경우에만 "Copy as cURL"로 폴백). 동기화 후 `agx use -m carbon -e max --feature-mode remy`로 고정합니다.
3. `~/.gemini/config/mcp_config.json`에 `"agx": {"command": "agx", "args": ["mcp-serve"]}`를 기존 MCP 설정을 유지한 채 병합합니다.
4. Tailscale 원격 HTTPS MCP도 필요하면 `agx mcp-http start --daemon --idle-timeout 60` 및 `agx mcp-http funnel on`을 실행하고, `agx mcp-http token --ttl 30m`으로 공인 URL, 30분 단기 토큰, 종료 명령 `tailscale funnel off`를 출력합니다.
```

---

<img src="../assets/gemini.svg" width="16" height="16" align="absmiddle" /> **어떻게 쿼터가 2배가 되나요?**

Google 계정은 IDE/CLI 쿼터(Antigravity / API)와 별개로 독립된 **Gemini 웹 에이전트 샌드박스 쿼터(`gemini.google.com/agent`)**를 제공합니다. `agx`는 웹의 `4 Carbon (effort=max)` 풀을 MCP 도구로 노출하여, Antigravity가 경량 `flash` 서브에이전트를 통해 무거운 아키텍처 추론과 코드 감사를 웹 컨테이너로 오프로드함으로써 메인 쿼터 소모를 절반 이하로 줄여 줍니다.

<img src="../assets/mcp.svg" width="16" height="16" align="absmiddle" /> **Antigravity에서 MCP 마운트 및 Subagent 생성 (2단계)**

1. **MCP 등록** (`~/.gemini/config/mcp_config.json`):

```json
{
  "mcpServers": {
    "agx": { "command": "agx", "args": ["mcp-serve"] }
  }
}
```

2. **Subagent로 작업 위임** — 채팅에 입력하거나 `.agents/rules/agx-offload.md`에 저장:

```markdown
심층 아키텍처 분석, 교차 코드 리뷰 또는 장시간 리서치 작업 시:
1. `define_subagent(Name="carbon-web", EnableMCPTools=True, ...)`로 MCP 도구가 활성화된 서브에이전트를 정의합니다.
2. `invoke_subagent(TypeName="carbon-web", Model="flash", ...)`로 호출하여 `agx_task_start` 및 `agx_task_status`를 통해 웹 4 Carbon에 비동기 위임합니다(`needs_approval` 상태면 사용자 확인 후 `agx_task_reply(action_choice="Deny")` 호출).
```

<img src="../assets/tailscale.svg" width="16" height="16" align="absmiddle" /> **Tailscale Funnel 공인 보안 HTTPS MCP (4줄 명령)**

```bash
./install.sh && agx login && agx use -m carbon -e max --feature-mode remy
agx mcp-http start --daemon --idle-timeout 60   # 로컬 127.0.0.1:18088 (:8080 Caddy와 충돌 없음)
agx mcp-http funnel on                          # /<192비트-비밀경로>만 HTTPS 443 h2로 마운트
agx mcp-http token --ttl 30m                    # 30분 자동 만료 토큰 발급 (종료: tailscale funnel off)
```

<img src="../assets/vertex.svg" width="16" height="16" align="absmiddle" /> **터미널 TUI, CLI 및 Vertex AI 게이트웨이**

```bash
agx                                              # 풀스크린 TUI (트랙패드 DECSET 1007 히스토리 스크롤 + 마우스 드래그 복사 동시 지원)
agx resume [키워드]                               # ID 없이 40~200턴 웹 채팅 검색·재개 (/more 더보기 및 Chrome 세션 자동 갱신)
agx -r https://share.gemini.google/ExAmPlEShArE  # 공유 링크 / URL / c_xxx 이어하기 (--classic 네이티브 스크롤백)
agx chat "@src/mcp_http.py 검토"                  # 단발성 CLI (@file 인라인 첨부; --output-format json)
agx gateway start --daemon                       # 로컬 127.0.0.1:18080 Vertex AI SDK 호환 게이트웨이
```

**공인 제로 트러스트 방어 요약**

| 방어 계층 | 보안 보장 |
|---|---|
| **192-bit 스텔스 경로** | 경로 불일치 시 빈 본문 `404` 반환 및 `Server` 헤더 제거로 CT 로그 스캐너 탐지 차단 |
| **HMAC 단기 제한 토큰** | `agt1` 토큰 자동 만료, `readonly`/`CIDR` 바인딩, `revoke <jti>` 즉시 폐기, 마스터 키 URL 노출 금지 |
| **Fail2Ban 및 Origin 차단** | 5회 실패 시 15분 IP 차단; 브라우저 교차 `Origin` `403` 차단으로 CSRF 및 DNS 리바인딩 방어 |
| **로컬 셸 미포함 및 `0600`** | 임의 셸 실행 도구 없음, MCP `@file` 비활성화, `154` 카드 사용자 승인 강제, 60분 유휴 자동 종료, `~/.config/agx/` `0600` 보호 |
