import type { Content } from './schema';
import { localPreview } from './preview-data';

const photos: [string, string][] = [
  ['sunrise-cypress', 'Sun through trees at dawn'],
  ['aerial-green', 'Aerial of a green and bunker'],
  ['pond-fairway', 'Sunlit fairway and pond'],
  ['long-shadows', 'Trees casting long shadows'],
  ['dusk-flag', 'Golfer at the flag, dusk'],
  ['club-sunset', 'Club head at sunset'],
  ['bunker-shot', 'Bunker shot'],
  ['red-trousers', 'Golfer under blue sky'],
  ['mountain-tee', 'Tee shot toward the mountains'],
  ['caddie-dunes', 'Caddie and bag in tall grass'],
  ['walking-bags', 'Players walking with bags'],
  ['caddies-lounge', "The caddies' lounge at TYB IGRCC"],
  ['misty-swing', 'Misty morning swing'],
  ['aerial-course', 'Aerial of the course'],
];
const eventPhotos = Array.from({ length: 40 }, (_, index) => {
  const number = String(index + 1).padStart(2, '0');
  return {
    id: `tyb-event-${number}`,
    file: `tyb-event-${number}.jpg`,
    alt: `TYB IGRCC event photograph ${number}`,
    kind: 'photo' as const,
    added: '8 Dec 2026',
  };
});

const plans = ['dogleg', 'carry', 'short'] as const;
const holePlans = ['short', 'carry', 'carry', 'dogleg', 'short', 'dogleg', 'carry', 'short', 'dogleg', 'carry', 'dogleg', 'short', 'carry', 'dogleg', 'short', 'carry', 'dogleg', 'short'] as const;

export function seedContent(): Content {
  return {
    brand: {
      siteTitle: 'TYB IGRCC',
      description: 'Eighteen holes on 230 acres in Abuja. Tukur Yusuf Buratai International Golf Resort and Country Club.',
      shareImage: 'sunrise-cypress',
      appStoreUrl: 'https://apps.apple.com/ng/app/tyb-igrcc-golf-club/id6759898608',
      playStoreUrl: 'https://play.google.com/store/apps/details?id=com.tyb.igcc',
      popup: {
        enabled: true,
        delayMs: 1400,
        appEyebrow: 'The app',
        appTitle: 'Your tee sheet, in your pocket.',
        appText: 'Book tee times, score your round and follow the leaderboard from your phone.',
        appNotNow: 'Not now, take me to the site',
        newsEyebrow: 'Club news',
        newsTitle: 'News from the fairway.',
        newsText: 'Results, induction days and course notices, sent to your inbox.',
        newsInterests: ['Results', 'Tournaments', 'Course notices', 'Induction days'],
        newsInterestsLegend: 'What would you like to hear about',
        newsButton: 'Subscribe',
        newsFine: 'You can unsubscribe at any time.',
        newsSuccessTitle: 'You are on the list.',
        newsSuccessText: 'Thank you. We will send results, induction days and course notices to your inbox.',
      },
    },
    nav: [
      { label: 'The Course', href: '/course', show: true },
      { label: 'Membership', href: '/membership', show: true },
      { label: 'Tournaments', href: '/scoreboard', show: true },
      { label: 'Club news', href: '/news', show: true },
    ],
    cta: { label: 'Book a tee time', href: '/book' },
    footer: {
      crestAlt: 'TYB IGRCC crest',
      clubName: 'Tukur Yusuf Buratai International Golf Resort & Country Club',
      address: 'Mambilla Barracks\nAbuja, Nigeria',
      findUsLabel: 'Find us',
      followLabel: 'Follow',
      onlineLabel: 'Online',
      instagram: '@tybgolfclub',
      x: 'tybgolfclub',
      xLabel: 'X',
      instagramLabel: '',
      website: 'tybigrcc.ng',
      patronLine: 'Life Patron: Gen. Tukur Yusuf Buratai (rtd)',
      credit: 'Designed and developed by AIQ Limited.',
      legal: '© Tukur Yusuf Buratai International Golf Resort & Country Club. All rights reserved',
      newsLabel: 'Club news',
      newsPrompt: 'News from the fairway.',
      newsButton: 'Sign up',
    },
    home: {
      seo: { title: 'TYB IGRCC · Come and Recreate', description: 'Eighteen holes on 230 acres in Abuja, owned by the soldiers who serve and the soldiers who served.' },
      hero: {
        headlineA: 'Come and',
        headlineB: 'Recreate.',
        subline: '18 Holes, Over 230 Acres, One Legacy built in the heart of Abuja by soldiers, for all who love the game.',
        primary: { label: 'Book a tee time', href: '/book' },
        secondary: { label: 'Request an introduction', href: '/membership#apply' },
        photo: 'aerial-green',
        statusLabel: 'The course today',
        courseStatus: 'Open, all eighteen holes',
      },
      tribute: {
        photo: 'buratai-portrait',
        heading: 'A life of service. A legacy beyond the course.',
        author: 'H.E. Lt. Gen. Tukur Yusufu Buratai (Rtd.), CFR',
        role: 'Former Chief of Army Staff & Former Nigerian Ambassador to the Republic of Benin',
        officers: [
          { role: 'Captain', name: 'Brig.-Gen. Nicholas Ashinze', photo: '' },
          { role: 'Vice Captain', name: 'Dr Ali Peters', photo: '' },
          { role: 'General Secretary', name: 'Prince Adetunji Adeyeye', photo: '' },
          { role: 'Lady Captain', name: 'Jumai Adamu', photo: '' },
          { role: 'Competition Secretary', name: 'David Gabriel', photo: '' },
          { role: 'Course Officer', name: 'Stephen Okpe', photo: '' },
          { role: 'Financial Secretary', name: 'Haastrup Samuel', photo: '' },
          { role: 'Treasurer', name: 'Isaiah Okonofua', photo: '' },
          { role: 'House and Bar Officer', name: 'Charles Ona', photo: '' },
        ],
      },
      gallery: {
        eyebrow: '',
        heading: 'Moments at TYB.',
        intro: '',
        photos: eventPhotos.map(({ id, alt }) => ({ photo: id, alt })),
      },
      land: { image: 'sunrise-cypress', eyebrow: '', line: 'A course to care for today. A destination to share with West Africa tomorrow.', link: { label: 'Our Impact', href: '#impact' } },
      story: {
        "eyebrow": "",
        "heading": "Eighteen holes. One beautiful Abuja morning.",
        "intro": "Fresh air, open skies and good company. From the first tee to the last putt, every hole asks something of you and gives back a story to share at the clubhouse.",
        "outLabel": "Out",
        "inLabel": "In",
        "stepSeconds": 5,
        "chapters": [
          {
            "title": "",
            "line": "",
            "photo": "sunrise-cypress"
          },
          {
            "title": "",
            "line": "",
            "photo": "sunrise-cypress"
          },
          {
            "title": "",
            "line": "",
            "photo": "aerial-green"
          },
          {
            "title": "",
            "line": "",
            "photo": "aerial-green"
          },
          {
            "title": "",
            "line": "",
            "photo": "pond-fairway"
          },
          {
            "title": "",
            "line": "",
            "photo": "long-shadows"
          },
          {
            "title": "",
            "line": "",
            "photo": "long-shadows"
          },
          {
            "title": "",
            "line": "",
            "photo": "dusk-flag"
          },
          {
            "title": "",
            "line": "",
            "photo": "dusk-flag"
          },
          {
            "title": "",
            "line": "",
            "photo": "club-sunset"
          },
          {
            "title": "",
            "line": "",
            "photo": "bunker-shot"
          },
          {
            "title": "",
            "line": "",
            "photo": "bunker-shot"
          },
          {
            "title": "",
            "line": "",
            "photo": "red-trousers"
          },
          {
            "title": "",
            "line": "",
            "photo": "red-trousers"
          },
          {
            "title": "",
            "line": "",
            "photo": "mountain-tee"
          },
          {
            "title": "",
            "line": "",
            "photo": "caddie-dunes"
          },
          {
            "title": "",
            "line": "",
            "photo": "caddie-dunes"
          },
          {
            "title": "",
            "line": "",
            "photo": "walking-bags"
          }
        ]
      },
      course: {
        link: { label: 'See all eighteen holes', href: '/course' },
      },
      membership: {
        eyebrow: '',
        heading: 'Every golfer has a first tee.',
        intro: 'New to golf or returning to the game, you deserve a proper welcome. Through structured induction, instruction and mentoring, we help golfers grow in skill, confidence and respect for the game.',
        link: { label: 'Ask about membership', href: '/membership' },
        steps: [
          { n: '01', title: 'The oath', line: 'Taken together, on the first tee.' },
          { n: '02', title: 'The clubhouse', line: 'A tour, and your first proper introduction.' },
          { n: '03', title: 'The reception', line: 'Drinks with the captain and the committee.' },
          { n: '04', title: 'The putt', line: 'A friendly contest run by the club professional.' },
        ],
      },
      impact: {
        heading: 'Recent milestones.',
        intro: 'These are recent ways TYB has supported the people and community around the game.',
        items: [
          {
            figure: '113',
            title: 'New members welcomed',
            line: 'In October 2026, TYB inducted 113 new members at its third induction kitty, with golf, an oath-taking and a clubhouse tour.',
            source: { label: 'Read report (Independent)', href: 'https://independent.ng/tyb-golf-club-inducts-ayu-wada-111-others-at-2026-kitty/' },
          },
          {
            figure: '2026',
            title: 'Better facilities for caddies',
            line: 'A new caddie shed opened in August with washrooms and a canteen for caddies serving members and guests.',
            source: { label: 'Read report (NAN)', href: 'https://nannews.ng/tyb-golf-club-inaugurates-new-caddy-shed-in-abuja/' },
          },
          {
            figure: '250+',
            title: 'Golfers at a national tournament',
            line: 'TYB hosted the 2025 African Natural Resources and Energy Investment Summit golf tournament, with at least 250 golfers taking part.',
            source: { label: 'Read report (NAN)', href: 'https://nannews.ng/oluwatola-wins-4th-afnis-golf-tournament/' },
          },
        ],
      },
      game: {
        eyebrow: '',
        heading: 'Competition brings us together.',
        intro: 'From the 300-player Captain’s Tee and the 400-player Ladies’ Open to the weekly Ladies’ Kitty, our competitions make room for talent, friendship and fair play. We have also hosted part of Nigeria’s 65th Independence golf week.',
        cardLabel: 'On the scoreboard',
        liveLabel: 'Live',
        finalLabel: 'Latest',
        thruLabel: 'Thru',
        emptyText: 'No tournament is on the scoreboard right now.',
        previewText: localPreview.scoreboard.text,
        previewLink: { ...localPreview.scoreboard.link },
        openLabel: 'Open the scoreboard',
        link: { label: 'See the scoreboard', href: '/scoreboard' },
      },
      caddies: {
        eyebrow: '',
        heading: 'A lounge of their own.',
        emphasis: 'lounge',
        text: 'In August 2026, TYB opened a new lounge for its caddies, with bathrooms, a canteen and a proper place to rest between rounds. It gives practical meaning to what members have long called them: co-owners of the club.',
        image: 'caddies-lounge',
      },
      app: {
        eyebrow: '',
        heading: 'Good service, before you reach the first tee.',
        text: 'Booking a time, following a round or checking your account should feel simple. The app brings those everyday services closer, while our people make the welcome personal.',
        features: ['Reserve a tee time and invite a guest', 'Score your round hole by hole', 'Follow tournament leaderboards live', 'Pay and check statements'],
        iosImage: 'app-ios-home',
        androidImage: 'app-android-book',
        videoPoster: 'app-video-poster',
        video: 'app-video',
        captionIos: 'iPhone',
        captionAndroid: 'Android',
        captionVideo: 'Watch the booking, 0:17',
      },
      finale: {
        eyebrow: '',
        headlineA: 'Come and',
        headlineB: 'Recreate.',
        text: 'Come to play, learn or compete. Leave with more than a score: good company, a course worth caring for, and a place in the Club’s story. Your first tee time can be the beginning.',
        button: { label: 'Request an introduction', href: '/membership#apply' },
      },
    },
    course: {
      seo: { title: 'The Course · TYB IGRCC', description: 'Eighteen holes on 230 acres in Abuja, drawn hole by hole.' },
      eyebrow: '',
      headingA: 'Eighteen',
      headingB: 'holes.',
      intro: 'Two hundred and thirty acres of Abuja, walked in good company. Pick a hole to see its plan.',
      photo: 'aerial-green',
      holeByHole: 'Hole by hole',
      planNote: 'Plans are drawn as illustrations in the yardage-book style. Official drawings will follow from the club.',
      holeNotePlaceholder: 'The head professional’s note for this hole will follow: where to aim the drive, what the green does, and the club to take.',
      scorecardEyebrow: 'Scorecard',
      scorecardHeading: 'The card, hole by hole.',
      scorecardNote: "Meters from the club scorecard: the gents’ tees (yellow, 5,495 m) and the ladies’ tees (red, 4,899 m). Par 72. Course rating and slope to follow.",
      holes: [{"no": 1, "par": 4, "metersMen": 340, "metersWomen": 292, "index": 2, "plan": "dogleg", "note": ""}, {"no": 2, "par": 3, "metersMen": 102, "metersWomen": 100, "index": 9, "plan": "short", "note": ""}, {"no": 3, "par": 5, "metersMen": 397, "metersWomen": 346, "index": 11, "plan": "dogleg", "note": ""}, {"no": 4, "par": 4, "metersMen": 349, "metersWomen": 266, "index": 8, "plan": "carry", "note": ""}, {"no": 5, "par": 5, "metersMen": 408, "metersWomen": 333, "index": 16, "plan": "dogleg", "note": ""}, {"no": 6, "par": 3, "metersMen": 191, "metersWomen": 190, "index": 4, "plan": "short", "note": ""}, {"no": 7, "par": 4, "metersMen": 360, "metersWomen": 315, "index": 6, "plan": "dogleg", "note": ""}, {"no": 8, "par": 4, "metersMen": 239, "metersWomen": 197, "index": 12, "plan": "carry", "note": ""}, {"no": 9, "par": 4, "metersMen": 253, "metersWomen": 193, "index": 15, "plan": "dogleg", "note": ""}, {"no": 10, "par": 4, "metersMen": 358, "metersWomen": 350, "index": 1, "plan": "carry", "note": ""}, {"no": 11, "par": 3, "metersMen": 179, "metersWomen": 143, "index": 3, "plan": "short", "note": ""}, {"no": 12, "par": 4, "metersMen": 287, "metersWomen": 275, "index": 14, "plan": "carry", "note": ""}, {"no": 13, "par": 4, "metersMen": 389, "metersWomen": 378, "index": 5, "plan": "dogleg", "note": ""}, {"no": 14, "par": 5, "metersMen": 438, "metersWomen": 428, "index": 17, "plan": "dogleg", "note": ""}, {"no": 15, "par": 4, "metersMen": 392, "metersWomen": 375, "index": 7, "plan": "dogleg", "note": ""}, {"no": 16, "par": 5, "metersMen": 432, "metersWomen": 392, "index": 18, "plan": "dogleg", "note": ""}, {"no": 17, "par": 3, "metersMen": 146, "metersWomen": 140, "index": 10, "plan": "short", "note": ""}, {"no": 18, "par": 4, "metersMen": 235, "metersWomen": 186, "index": 13, "plan": "carry", "note": ""}],
    },
    membership: {
      seo: { title: 'Membership · TYB IGRCC', description: 'By induction, a new class every season. Plans and how to apply.' },
      eyebrow: '',
      headingA: 'By',
      headingB: 'induction.',
      intro: 'There is no queue to join and no form to fill in blind. You are introduced, you play with the club, and the committee welcomes each new class.',
      photo: 'dusk-flag',
      primary: { label: 'Become a member', href: '#apply' },
      secondary: { label: 'See the plans', href: '#plans' },
      howEyebrow: 'How it works',
      steps: [
        { n: '01', title: 'Introduced', line: 'A member proposes you and a second member supports it.' },
        { n: '02', title: 'Played', line: 'A round with members of the committee.' },
        { n: '03', title: 'Inducted', line: 'You take the oath with the whole class, then tour the clubhouse.' },
        { n: '04', title: 'Welcomed', line: 'A reception with the captain, and a putting contest to close.' },
      ],
      includesEyebrow: 'What it includes',
      includesHeading: 'The course, the clubhouse, the company.',
      includes: [
        'Play the eighteen holes on the days the course is open',
        'Book tee times and invite guests from the app',
        'Enter the kitties, the captain’s tournament and the opens',
        'Use the clubhouse, putting green and driving range',
        'Take part in induction days, socials and prize-givings',
      ],
      plansEyebrow: 'Plans',
      plansHeading: 'Choose how you belong.',
      plansNote: 'Choose the membership category that fits you, then complete your application. The committee will confirm the details with you.',
      plansEmpty: 'The plans are being updated. Please call the club.',
      previewPlans: localPreview.membership.plans.map((plan) => ({ ...plan, benefits: [...plan.benefits] })),
      previewPlansNote: localPreview.membership.plansNote,
      previewFormNote: localPreview.membership.formNote,
      formEyebrow: 'Become a member',
      formHeadingA: 'Start your',
      formHeadingB: 'application.',
      formSteps: ['Send your application', 'A member introduces you', 'Play a round with the committee', 'Join the next induction day'],
      formNote: 'The membership committee reviews every application.',
      consent: 'I agree to the club rules and to be contacted about my application.',
      submit: 'Submit application',
      fine: 'Nothing is charged until you are elected.',
      talk: 'Prefer to talk first? Ask the secretary at Mambilla Barracks, Abuja.',
      successTitle: 'Application sent.',
      successText: 'The membership committee will be in touch on WhatsApp or email. Keep this reference.',
      dropLabel: 'The club',
      dropLine: 'More than six hundred members, and the list is still growing.',
      dropEyebrow: 'Members',
      dropBig: '600+',
    },
    book: {
      seo: { title: 'Book a tee time · TYB IGRCC', description: 'Request a tee time at TYB IGRCC, Mambilla Barracks, Abuja. Members can book instantly in the app.' },
      back: 'Back to the club',
      headingA: 'Book a',
      headingB: 'tee time.',
      sentA: 'Request',
      sentB: 'sent.',
      wentA: 'That time',
      wentB: 'went.',
      photo: 'aerial-green',
      firstTee: '06:40',
      lastTee: '08:08',
      intervalMinutes: 8,
      maxPlayers: 4,
      daysAhead: 7,
      blocked: ['06:40', '06:48', '07:12', '07:44'],
      sampleLabel: false,
      sampleBadgeLabel: localPreview.booking.badgeLabel,
      sampleNote: 'Sample availability until the starter connects the live tee sheet.',
      appNote: 'Members can book instantly in the app. This form sends a request to the starter.',
      previewAppNote: localPreview.booking.appNote,
      chooseTime: 'Choose a time',
      playersHelp: 'Up to four players per time.',
      whoHeading: 'Who is playing',
      confirmHeading: 'Check and send',
      rulesLabel: 'I have read the club rules and etiquette.',
      afterNote: 'The starter confirms every request by WhatsApp. Nothing is charged now.',
      sentHeading: 'Your request is with the starter.',
      sentText: 'You will hear back on WhatsApp before the day. Keep this reference if you need to change or cancel.',
      takenText: 'Someone asked for it a moment before you. Pick one of the nearest times instead.',
      waitingNote: 'We will message you if it opens up again.',
      sentEyebrow: 'Request sent',
      sentLine: 'The starter confirms by WhatsApp before the day.',
      nearestHeading: 'Nearest open times',
      noOtherTimes: 'No other times are open on this day.',
      anotherDay: 'Or try another day',
      chooseAnother: 'Choose another time',
    },
    newsPage: {
      seo: { title: 'Club news · TYB IGRCC', description: 'Results, induction days and course notices from TYB IGRCC.' },
      eyebrow: '',
      headingA: 'News from',
      headingB: 'the fairway.',
      intro: 'Results, induction days and course notices.',
      empty: 'No news has been published yet.',
      readMore: 'Read the story',
      back: 'All club news',
      previewNotice: localPreview.news.notice,
      previewArticleNotice: localPreview.news.articleNotice,
      previewPost: { ...localPreview.news.post },
    },
    media: [
      ...photos.map(([id, alt]) => ({ id, file: `${id}.jpg`, alt, kind: 'photo' as const, added: '7 Nov 2026' })),
      { id: 'crest', file: 'crest.png', alt: 'TYB IGRCC crest', kind: 'logo' as const, added: '7 Nov 2026' },
      { id: 'app-ios-home', file: 'app-ios-home.jpg', alt: 'The TYB IGRCC app on iPhone, home screen', kind: 'app' as const, added: '7 Nov 2026' },
      { id: 'app-ios-book', file: 'app-ios-book.jpg', alt: 'The TYB IGRCC app on iPhone, booking a tee time', kind: 'app' as const, added: '7 Nov 2026' },
      { id: 'app-android-home', file: 'app-android-home.jpg', alt: 'The TYB IGRCC app on Android, home screen', kind: 'app' as const, added: '7 Nov 2026' },
      { id: 'app-android-book', file: 'app-android-book.jpg', alt: 'The TYB IGRCC app on Android, booking a tee time', kind: 'app' as const, added: '7 Nov 2026' },
      { id: 'app-video-poster', file: 'app-video-poster.jpg', alt: 'Booking a tee time from the phone, video still', kind: 'app' as const, added: '7 Nov 2026' },
      { id: 'app-video', file: 'app-video.mp4', alt: 'Booking a tee time from the phone', kind: 'video' as const, added: '7 Nov 2026' },
      ...eventPhotos,
    ],
  };
}
