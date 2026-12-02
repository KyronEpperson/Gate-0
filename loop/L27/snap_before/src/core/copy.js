/* Gate 0 — every user-facing string from the handoff, character for character.
   Source: /home/claude/gate0_handoff.txt. Do not retype these in screens; read them from Gate0.copy.
   Quotation marks that the handoff uses only as notation around a line (S2 greetings, S4 descriptions,
   S5/S8/S9 lines) are not part of the string. Ride quotes keep their straight quotes: the handoff's
   "인용구" column shows them as quotations on the card.
   Templates keep the handoff's own placeholders ([이름], [VEHICLE], [ACTION]); fill them with
   Gate0.copy.fill(template, { "이름": "...", VEHICLE: "...", ACTION: "..." }). */
(function () {
  "use strict";
  var G = (window.Gate0 = window.Gate0 || {});

  var copy = {
    brand: { app: "Gate 0", studio: "Moonbrew Studio" },

    // Handoff 13.3: undecided splash tagline candidates (not shown anywhere until she picks one).
    taglineCandidates: [
      "조금 더 나은 내일로 떠나는 작은 여행",
      "A small trip to a kinder tomorrow",
      "존재하지 않는 문, 그래서 무엇이든 될 수 있는 문",
      "매일 밤 열리는, 당신만의 작은 문"
    ],

    s1: {
      // Array of stanzas; each stanza is an array of lines.
      monologue: [
        [
          "공항의 모든 게이트에는 번호가 있고,",
          "각자 정해진 목적지로 향합니다.",
          "하지만 Gate 0은 다릅니다."
        ],
        [
          "어떤 항공사의 시간표에도, 어떤 지도에도 없습니다.",
          "이 문 너머는 아직 정해지지 않은,",
          "당신이 만들어가는 차원이기 때문이에요."
        ],
        [
          "존재하지 않는 문,",
          "그래서 무엇이든 될 수 있는 문."
        ],
        [
          "모든 가능성이 다시 0에서 시작되는 곳,",
          "Gate 0은 매일 밤 당신을 위해 열립니다."
        ]
      ],
      skip: "건너뛰기"
    },

    s2: {
      greetings: [
        "좋은 밤이에요. 오늘 밤도 여행할 준비 되셨나요?",
        "어서 오세요. 오늘 밤도 문이 열렸어요.",
        "여행자님, 오늘 밤도 무사히 도착하셨네요."
      ],
      button: "입장하기"
    },

    s3: {
      sign: "GATE 0 TERMINAL",
      lines: ["마지막 출발 안내입니다.", "오늘 밤도 입장하시겠습니까?"],
      button: "문 열기"
    },

    s4: {
      title: "오늘 밤은 어떤 여행인가요?",
      nights: [
        { id: "plain", name: "평범한 밤", desc: "그냥 편안하게 쉬고 싶어요" },
        { id: "hopeful", name: "기대되는 밤", desc: "내일의 좋은 가능성을 만나고 싶어요" },
        { id: "heavy", name: "무거운 밤", desc: "오늘의 마음을 조금 내려놓고 싶어요" },
        { id: "wish", name: "간절한 밤", desc: "정말 이루고 싶은 것이 있어요" }
      ]
    },

    s5: {
      // plain / hopeful: the handoff gives no S5 wording ("가볍고 짧은 흐름").
      heavy: {
        title: "오늘 밤, 마음에 있는 걸 적어보세요",
        button: "내려놓기",
        lines: [
          "오늘 밤, 해결하지 않아도 되는 것들을 잠시 이곳에 두고 가세요.",
          "이제 가벼워졌습니다."
        ]
      },
      wish: {
        categories: [
          { id: "love", name: "사랑", prompt: "지금 마음에 품고 있는 사람이나 관계에 대해 적어보세요" },
          { id: "career", name: "커리어", prompt: "이루고 싶은 일이나 목표를 적어보세요" },
          { id: "self", name: "나 자신", prompt: "되고 싶은 나의 모습을 적어보세요" },
          { id: "other", name: "기타", prompt: "지금 가장 이루고 싶은 걸 적어보세요" }
        ],
        title: "오늘 밤, 마음속에 품고 있는 것을 이곳에 맡겨주세요",
        button: "여기에 맡겨두기",
        line: "당신의 바람을 잠시 이곳에 맡겨두었습니다. 오늘 밤에는 결과를 쫓지 않아도 괜찮아요."
      }
    },

    // S6 / profile: Future Self (handoff 8).
    futureSelf: {
      title: "미래의 나",
      fields: { name: "이름", year: "연도", identity: "한 줄 정체성" },
      questions: [
        "당신은 무엇을 믿나요?",
        "당신은 아침을 어떻게 보내나요?",
        "당신은 더 이상 견디지 않는 게 뭔가요?",
        "무서웠을 때 당신은 무엇을 했나요?",
        "당신은 더 이상 기다리지 않기로 한 게 뭔가요?"
      ]
    },

    s7: {
      lead: "오늘 당신을 데리러 올 것은...",
      // Template: fill "[이름]" with the ride's Korean name.
      announce: "오늘 당신을 태울 탈것은 [이름]입니다. 어디로 향할지는 도착하기 전까지 알 수 없습니다.",
      rides: [
        {
          id: "train", no: "01", en: "Starlight Train", ko: "별빛 열차",
          desc: "천천히, 하지만 확실하게. 당신을 새로운 세계로 데려가는 열차예요.",
          quote: "\"때로는, 천천히 가는 것이 더 멀리 가요.\"",
          tag: "A KINDER TOMORROW"
        },
        {
          id: "ferry", no: "02", en: "Resonance Ferry", ko: "레조넌스 페리",
          desc: "고요한 물 위를 건너는 페리. 익숙한 경계를 넘어, 새로운 가능성으로.",
          quote: "\"흐르는 대로, 결국 닿게 될 거예요.\"",
          tag: "A CALMER WORLD"
        },
        {
          id: "comet", no: "03", en: "Comet Carriage", ko: "코멧 캐리지",
          desc: "별똥별을 타고, 찰나의 순간에. 당신의 소원이 향하는 곳으로 이동해요.",
          quote: "\"지금, 상상하는 그곳이 이미 가까워요.\"",
          tag: "A BOLDER ME"
        },
        {
          id: "liner", no: "04", en: "Drift Liner", ko: "드리프트 라이너",
          desc: "정해진 노선은 없어요. 어디로 갈지는 타봐야 알 수 있어요.",
          quote: "\"모르는 길이 더 멋진 풍경을 보여줄지 몰라요.\"",
          tag: "A FREER ME"
        },
        {
          id: "mist", no: "05", en: "Mist Crossing", ko: "미스트 크로싱",
          desc: "안개 속을 지나, 보이지 않는 반대편으로. 지금은 흐릿해도, 분명히 닿을 수 있어요.",
          quote: "\"보이지 않아도, 길은 이어져 있어요.\"",
          tag: "A DEEPER ME"
        },
        {
          id: "elevator", no: "06", en: "Moon Elevator", ko: "문 엘리베이터",
          desc: "달빛을 따라, 다른 층의 현실로. 지금보다 조금 더 높은 시선으로 이동해요.",
          quote: "\"지금, 한 층 더 올라가 볼까요?\"",
          tag: "A HIGHER PERSPECTIVE"
        }
      ]
    },

    s8: {
      lines: [
        "우주 항로를 계산 중입니다.",
        "당신의 현실이 재구성되고 있습니다.",
        "지금 느끼는 불안감은 새로운 차원으로 이동하는 중력가속도일 뿐입니다.",
        "가장 완벽한 엔딩을 향해 정렬 중입니다."
      ]
    },

    s9: {
      arrival: "도착했습니다. 당신은 새로운 Verse에 착륙했습니다.",
      affirmationLabel: "오늘의 확언",
      futureLabel: "미래의 나로부터",
      actionLabel: "내일의 작은 이동",
      actionExample: "내일, 하고 싶었던 일 하나를 5분만 시작해보세요",
      actionCheck: "내일 해볼게요",
      emailLabel: "아침 도착 리포트 받기",
      mailPending: "준비 중",
      closing: "이제 편안히 쉬어도 됩니다. 좋은 밤. 내일 다시 만나요.",
      foreshadow: "눈을 감으면, 여행은 계속됩니다."
    },

    universe: {
      title: "나의 여정 기록",
      titleEn: "My Universe",
      summaryTitle: "월간 요약",
      summary: {
        visits: "이번 달 방문 횟수",
        topNight: "가장 많이 선택한 밤의 종류",
        actionsDone: "완료한 작은 이동 개수"
      },
      closing: "당신의 현실은, 쌓인 선택들로 만들어지고 있습니다."
    },

    // Morning email direction (handoff 8). Template: [VEHICLE], [ACTION] are Mailchimp merge tags.
    morningEmail: "새로운 Verse에 도착했습니다. 좋은 아침이에요. 어젯밤 당신은 [VEHICLE]를 타고 떠났어요. 오늘의 한 가지 이동: [ACTION]"
  };

  // Replace [KEY] placeholders. Unknown keys are left as written.
  Object.defineProperty(copy, "fill", {
    enumerable: false,
    value: function (template, map) {
      return String(template).replace(/\[([^\]]+)\]/g, function (m, k) {
        return map && Object.prototype.hasOwnProperty.call(map, k) ? String(map[k]) : m;
      });
    }
  });

  // Lookups by id (non-enumerable so the copy check sees only strings).
  Object.defineProperty(copy, "night", {
    enumerable: false,
    value: function (id) { return copy.s4.nights.filter(function (n) { return n.id === id; })[0] || null; }
  });
  Object.defineProperty(copy, "ride", {
    enumerable: false,
    value: function (id) { return copy.s7.rides.filter(function (r) { return r.id === id; })[0] || null; }
  });
  Object.defineProperty(copy, "wishCategory", {
    enumerable: false,
    value: function (id) { return copy.s5.wish.categories.filter(function (c) { return c.id === id; })[0] || null; }
  });

  G.copy = copy;
})();
