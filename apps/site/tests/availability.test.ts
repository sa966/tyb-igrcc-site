import { describe, expect, it } from 'vitest';
import { allTimes, daysFrom, lagosNow, nearestOpen, slotsFor, summary } from '@/lib/availability';
import { toCsv } from '@/lib/csv';
import { seedContent } from '@/lib/seed';

const book = seedContent().book;
const early = { date: '2026-11-01', time: '05:00' };

describe('tee sheet', () => {
  it('lists times from first to last tee at the interval', () => {
    const t = allTimes(book);
    expect(t[0]).toBe('06:40');
    expect(t[1]).toBe('06:48');
    expect(t[t.length - 1]).toBe('08:08');
  });
  it('marks CMS-blocked, requested and past times as taken; declined requests reopen', () => {
    const reqs = [{ date: '2026-11-14', time: '07:04', status: 'new' as const }, { date: '2026-11-14', time: '07:20', status: 'declined' as const }];
    const s = slotsFor(book, '2026-11-14', reqs, early);
    const by = (t: string) => s.find((x) => x.time === t)!.state;
    expect(by('06:40')).toBe('taken');
    expect(by('07:04')).toBe('taken');
    expect(by('07:20')).toBe('open');
    expect(slotsFor(book, '2026-11-14', [], { date: '2026-11-14', time: '07:10' }).find((x) => x.time === '07:04')!.state).toBe('taken');
  });
  it('finds the next open time and the nearest alternatives', () => {
    const sum = summary(book, [], { date: '2026-11-07', time: '23:00' });
    expect(sum.openToday).toBe(0);
    expect(sum.next).toEqual({ date: '2026-11-08', time: '06:56' });
    expect(nearestOpen(slotsFor(book, '2026-11-14', [], early), '07:04', 2)).toHaveLength(2);
  });
  it('counts days across a month end and shifts to Abuja time', () => {
    expect(daysFrom('2026-11-29', 3)).toEqual(['2026-11-29', '2026-11-30', '2026-12-01']);
    expect(lagosNow(new Date('2026-11-07T23:30:00Z'))).toEqual({ date: '2026-11-08', time: '00:30' });
  });
});

describe('csv', () => {
  it('quotes cells and neutralises spreadsheet formulas', () => {
    const out = toCsv([['a', 'b,c', 'say "hi"'], ['=HYPERLINK("x")', '+1', null]]);
    expect(out).toContain('"b,c"');
    expect(out).toContain('"say ""hi"""');
    expect(out).toContain(`"'=HYPERLINK(""x"")"`);
    expect(out).toContain("'+1");
  });
});
