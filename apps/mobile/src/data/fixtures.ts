import type { HandicapGrade } from "@tyb/schema";
import { avatars, type AvatarSource } from "./avatars";

export { avatars };
export type { AvatarSource };

export function toParLabel(diff: number) {
  if (diff === 0) return "E";
  return diff > 0 ? `+${diff}` : `${diff}`;
}

export const brand = {
  name: "TYB",
  fullName: "TYB International Golf Resort & Country Club",
  tagline: "Modern Nigerian Golf.",
  line: "Play smarter. Book your next round. Track your game. Grow your stats.",
};

export interface Golfer {
  id: string;
  name: string;
  username: string;
  membershipNo?: string;
  avatar: AvatarSource;
  grade?: HandicapGrade;
  index?: number;
  rounds: number;
  paid?: boolean;
  checkedIn?: boolean;
  isGuest?: boolean;
  phone?: string;
}

export const currentGolfer: Golfer = {
  id: "g-001",
  name: "Adeola Bankole",
  username: "adeola.b",
  membershipNo: "TYB-2019-0447",
  avatar: avatars.adeola,
  grade: "B",
  index: 11.4,
  rounds: 128,
};

export const marshalOnDuty = {
  id: "m-004",
  name: "Chike Nwosu",
  role: "Course Marshal · Zone 2",
  avatar: avatars.marshal,
};

export const starterOnDuty = {
  id: "s-002",
  name: "Amaka Obiora",
  role: "Starter · First Tee",
  avatar: avatars.starter,
};

export const golfers: Golfer[] = [
  {
    id: "g-002",
    name: "Ifeoma Chukwu",
    username: "ifeoma.c",
    membershipNo: "TYB-2021-0912",
    avatar: avatars.ifeoma,
    grade: "A",
    index: 3.2,
    rounds: 214,
    paid: true,
    checkedIn: true,
  },
  {
    id: "g-003",
    name: "Tunde Salami",
    username: "tunde.s",
    membershipNo: "TYB-2018-0233",
    avatar: avatars.tunde,
    grade: "C",
    index: 17.6,
    rounds: 87,
    paid: true,
    checkedIn: false,
  },
  {
    id: "g-004",
    name: "Ngozi Eze",
    username: "ngozi.e",
    membershipNo: "TYB-2022-1140",
    avatar: avatars.ngozi,
    grade: "B",
    index: 9.8,
    rounds: 64,
    paid: false,
    checkedIn: false,
  },
  {
    id: "g-005",
    name: "Bola Adeniyi",
    username: "bola.a",
    avatar: avatars.bola,
    grade: "D",
    index: 23.1,
    rounds: 19,
    isGuest: true,
    phone: "+234 803 118 4420",
    paid: true,
    checkedIn: false,
  },
  {
    id: "g-006",
    name: "Kelechi Obi",
    username: "kelechi.o",
    membershipNo: "TYB-2020-0688",
    avatar: avatars.kelechi,
    grade: "E",
    index: 29.4,
    rounds: 11,
    paid: false,
    checkedIn: false,
  },
];

export interface Equipment {
  id: string;
  label: string;
  detail: string;
}

export const equipment: Equipment[] = [
  { id: "e-1", label: "Titleist TSR3 Driver", detail: "9.0° · Ventus Blue 6S" },
  { id: "e-2", label: "Mizuno Pro 245 Irons", detail: "4–PW · Modus3 Tour 120" },
  { id: "e-3", label: "Vokey SM10 Wedges", detail: "52° · 56° · 60°" },
  { id: "e-4", label: "Scotty Cameron Phantom 5", detail: "34\" · SuperStroke 2.0" },
];

export interface BookingDate {
  id: string;
  weekday: string;
  day: string;
  label?: string;
}

export const bookingDates: BookingDate[] = [
  { id: "d-1", weekday: "Fri", day: "14", label: "Today" },
  { id: "d-2", weekday: "Sat", day: "15", label: "Tomorrow" },
  { id: "d-3", weekday: "Sun", day: "16" },
  { id: "d-4", weekday: "Mon", day: "17" },
  { id: "d-5", weekday: "Tue", day: "18" },
  { id: "d-6", weekday: "Wed", day: "19" },
  { id: "d-7", weekday: "Thu", day: "20" },
];

export interface TeeTime {
  id: string;
  time: string;
  period: "morning" | "afternoon" | "evening";
  course: string;
  holes: number;
  capacity: number;
  booked: number;
  price: number;
}

export const teeTimes: TeeTime[] = [
  { id: "t-1", time: "06:20", period: "morning", course: "Lagoon Course", holes: 18, capacity: 4, booked: 1, price: 18000 },
  { id: "t-2", time: "06:40", period: "morning", course: "Lagoon Course", holes: 18, capacity: 4, booked: 4, price: 18000 },
  { id: "t-3", time: "07:00", period: "morning", course: "Lagoon Course", holes: 18, capacity: 4, booked: 2, price: 18000 },
  { id: "t-4", time: "07:20", period: "morning", course: "Palm Nine", holes: 9, capacity: 4, booked: 3, price: 11500 },
  { id: "t-5", time: "12:40", period: "afternoon", course: "Lagoon Course", holes: 18, capacity: 4, booked: 0, price: 15000 },
  { id: "t-6", time: "13:00", period: "afternoon", course: "Lagoon Course", holes: 18, capacity: 4, booked: 2, price: 15000 },
  { id: "t-7", time: "13:20", period: "afternoon", course: "Palm Nine", holes: 9, capacity: 4, booked: 4, price: 9500 },
  { id: "t-8", time: "16:20", period: "evening", course: "Lagoon Course", holes: 9, capacity: 4, booked: 1, price: 12500 },
  { id: "t-9", time: "16:40", period: "evening", course: "Palm Nine", holes: 9, capacity: 4, booked: 3, price: 9500 },
];

export interface UpcomingTee {
  id: string;
  date: string;
  time: string;
  course: string;
  players: number;
  paid: boolean;
  checkedIn: boolean;
  queued?: boolean;
}

export const upcomingTees: UpcomingTee[] = [
  { id: "u-1", date: "Sat 15 Aug", time: "07:00", course: "Lagoon Course · 18", players: 4, paid: true, checkedIn: false },
  { id: "u-2", date: "Wed 19 Aug", time: "16:40", course: "Palm Nine · 9", players: 2, paid: false, checkedIn: false },
  { id: "u-3", date: "Sun 23 Aug", time: "06:40", course: "Lagoon Course · 18", players: 3, paid: true, checkedIn: false, queued: true },
];

export const heroTee = {
  id: "u-0",
  course: "Lagoon Course",
  holes: 18,
  date: "Today, Fri 14 Aug",
  time: "16:20",
  tee: "Tee 1 · White",
  players: 4,
  paid: true,
  checkedIn: false,
  countdown: { hours: 2, minutes: 47, seconds: 12 },
};

export interface RoundScore {
  golferId: string;
  name: string;
  grade: string;
  avatar: AvatarSource;
  thru: number;
  today: number;
  total: number;
  holes: (number | null)[];
}

export const leaderboard: RoundScore[] = [
  {
    golferId: "g-002",
    name: "Ifeoma Chukwu",
    grade: "A",
    avatar: avatars.ifeoma,
    thru: 12,
    today: -3,
    total: -5,
    holes: [4, 3, 5, 4, 4, 3, 4, 5, 4, 3, 4, 4, null, null, null, null, null, null],
  },
  {
    golferId: "g-001",
    name: "Adeola Bankole",
    grade: "B",
    avatar: avatars.adeola,
    thru: 12,
    today: 0,
    total: 1,
    holes: [4, 4, 5, 5, 4, 3, 4, 5, 5, 4, 4, 3, null, null, null, null, null, null],
  },
  {
    golferId: "g-003",
    name: "Tunde Salami",
    grade: "C",
    avatar: avatars.tunde,
    thru: 12,
    today: 4,
    total: 6,
    holes: [5, 4, 6, 5, 5, 4, 4, 6, 5, 4, 5, 4, null, null, null, null, null, null],
  },
  {
    golferId: "g-004",
    name: "Ngozi Eze",
    grade: "B",
    avatar: avatars.ngozi,
    thru: 11,
    today: 7,
    total: 9,
    holes: [5, 5, 6, 6, 4, 4, 5, 6, 5, 5, 5, null, null, null, null, null, null, null],
  },
];

export const activeRound = {
  id: "r-2201",
  course: "Lagoon Course",
  format: "Individual · Stroke play",
  hole: 13,
  par: 4,
  yards: 412,
  startedAt: "13:05",
  players: leaderboard,
};

export interface ActiveRound {
  id: string;
  course: string;
  startedAt: string;
  hole: number;
  players: RoundScore[];
  queued?: boolean;
}

export const activeRounds: ActiveRound[] = [
  { id: "r-2201", course: "Lagoon Course", startedAt: "13:05", hole: 13, players: leaderboard },
  { id: "r-2202", course: "Palm Nine", startedAt: "14:20", hole: 6, players: leaderboard.slice(0, 3), queued: true },
  { id: "r-2203", course: "Lagoon Course", startedAt: "15:40", hole: 2, players: leaderboard.slice(1, 3) },
];

export interface RecentRound {
  id: string;
  date: string;
  course: string;
  score: number;
  toPar: number;
  points: number;
}

export const recentRounds: RecentRound[] = [
  { id: "rr-1", date: "Tue 11 Aug", course: "Lagoon Course · 18", score: 82, toPar: 10, points: 34 },
  { id: "rr-2", date: "Sat 8 Aug", course: "Palm Nine · 9", score: 41, toPar: 5, points: 18 },
  { id: "rr-3", date: "Wed 5 Aug", course: "Lagoon Course · 18", score: 79, toPar: 7, points: 37 },
  { id: "rr-4", date: "Sun 2 Aug", course: "Lagoon Course · 18", score: 85, toPar: 13, points: 31 },
];

export interface InvitedGame {
  id: string;
  host: string;
  hostAvatar: AvatarSource;
  format: string;
  when: string;
  course: string;
}

export const invitedGames: InvitedGame[] = [
  {
    id: "i-1",
    host: "Ifeoma Chukwu",
    hostAvatar: avatars.ifeoma,
    format: "Pairs · Stableford",
    when: "Sat 15 Aug · 07:00",
    course: "Lagoon Course",
  },
  {
    id: "i-2",
    host: "Tunde Salami",
    hostAvatar: avatars.tunde,
    format: "Team · Match play",
    when: "Sun 16 Aug · 06:40",
    course: "Palm Nine",
  },
];

export const handicapHistory = [
  { month: "Feb", index: 14.6 },
  { month: "Mar", index: 14.1 },
  { month: "Apr", index: 13.2 },
  { month: "May", index: 13.5 },
  { month: "Jun", index: 12.4 },
  { month: "Jul", index: 11.9 },
  { month: "Aug", index: 11.4 },
];

export const scoreTrend = [
  { round: "R1", score: 89 },
  { round: "R2", score: 86 },
  { round: "R3", score: 88 },
  { round: "R4", score: 84 },
  { round: "R5", score: 85 },
  { round: "R6", score: 82 },
  { round: "R7", score: 79 },
  { round: "R8", score: 82 },
];
