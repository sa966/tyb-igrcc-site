import type { Metadata } from 'next';
import { connection } from 'next/server';
import { getContent } from '@/lib/store';
import { resolveMedia } from '@/lib/media';
import { daysFrom, lagosNow } from '@/lib/availability';
import { listPosts } from '@/lib/news';
import EventGallery from '@/components/EventGallery';
import Hero from '@/components/Hero';
import Photo from '@/components/Photo';
import Reveal from '@/components/Reveal';
import RoundStory from '@/components/RoundStory';
import Terrain from '@/components/Terrain';
import PhoneMock from '@/components/PhoneMock';
import VideoPhone from '@/components/VideoPhone';
import BallDrop from '@/components/BallDrop';
import Tribute from '@/components/Tribute';
import { StorePill } from '@/components/Popups';
import { LinkArrow, Btn, WithEm } from '@/components/ui';
import { FinaleCup } from '@/components/FinaleCup';

export async function generateMetadata(): Promise<Metadata> {
  const c = await getContent();
  return { title: c.home.seo.title, description: c.home.seo.description, alternates: { canonical: '/' } };
}

export default async function Home() {
  await connection();
  const c = await getContent();
  const h = c.home;
  const days = daysFrom(lagosNow().date, c.book.daysAhead);
  const posterM = resolveMedia(c.media, h.app.videoPoster);
  const videoM = resolveMedia(c.media, h.app.video);
  const tributePhoto = resolveMedia(c.media, h.tribute.photo);
  const tributePeople = [
    {
      key: 'patron',
      label: 'Life Patron',
      role: h.tribute.role,
      name: h.tribute.author,
      src: tributePhoto?.src ?? null,
      alt: tributePhoto?.alt ?? '',
    },
    ...h.tribute.officers.map((officer) => {
      const media = resolveMedia(c.media, officer.photo);
      return {
        key: `officer-${officer.role}`,
        label: officer.role,
        role: officer.role,
        name: officer.name,
        src: media?.src ?? null,
        alt: media?.alt ?? '',
      };
    }),
  ];
  const eventPhotos = h.gallery.photos.flatMap((item) => {
    const media = resolveMedia(c.media, item.photo);
    return media ? [{ id: media.id, src: media.src, alt: item.alt || media.alt }] : [];
  });
  const news = (await listPosts(1)).posts;
  const ld = {
    '@context': 'https://schema.org',
    '@type': 'GolfCourse',
    name: c.footer.clubName,
    description: c.brand.description,
    address: { '@type': 'PostalAddress', streetAddress: c.footer.address.split('\n')[0], addressLocality: 'Abuja', addressCountry: 'NG' },
    url: process.env.SITE_URL || 'http://localhost:3100',
  };

  return (
    <main id="main">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(ld).replace(/</g, '\\u003c') }} />
      <Hero
        headlineA={h.hero.headlineA}
        headlineB={h.hero.headlineB}
        subline={h.hero.subline}
        primary={h.hero.primary}
        secondary={h.hero.secondary}
        bookHeading={c.cta.label}
        maxPlayers={c.book.maxPlayers}
        days={days}
        sample={c.book.sampleLabel}
        photoMain={<Photo id={h.hero.photo} shape="none" sizes="100vw" priority />}
      />

      {/* The club's Life Patron */}
      <section className="tribute-section" id="club" aria-labelledby="tribute-title">
        <h2 id="tribute-title" className="sr-only">A tribute to General Tukur Yusufu Buratai</h2>
        <div className="wrap tribute-grid">
          <Tribute heading={h.tribute.heading} people={tributePeople} />
        </div>
      </section>

      {/* The round: the course, told hole by hole on scroll */}
      <RoundStory
        eyebrow={h.story.eyebrow}
        heading={h.story.heading}
        intro={h.story.intro}
        courseLink={h.course.link}
        outLabel={h.story.outLabel}
        inLabel={h.story.inLabel}
        stepSeconds={h.story.stepSeconds}
        chapters={h.story.chapters.map((ch, i) => {
          const hole = c.course.holes[i];
          return { no: i + 1, title: ch.title, line: ch.line, kind: hole?.plan ?? 'dogleg', photo: ch.photo, par: hole?.par ?? null, men: hole?.metersMen ?? null, ladies: hole?.metersWomen ?? null, index: hole?.index ?? null };
        })}
        photos={Object.fromEntries([...new Set(h.story.chapters.map((ch) => ch.photo))].map((id) => [id, <Photo key={id} id={id} shape="none" sizes="100vw" />]))}
      />

      {/* The land */}
      <section className="bleed" aria-labelledby="land-h">
        <Photo id={h.land.image} shape="none" sizes="100vw" className="bleed-img" />
        <div className="bleed-scrim" />
        <div className="wrap bleed-in">
          <Reveal>
            <h2 id="land-h" className="bleed-line">
              {h.land.line}
            </h2>
            {h.land.eyebrow && <p className="mono bleed-eyebrow">{h.land.eyebrow}</p>}
            {h.land.link.label && h.impact.items.length > 0 && (
              <p style={{ marginTop: 28 }}>
                <LinkArrow to={h.land.link} tone="deep" />
              </p>
            )}
          </Reveal>
        </div>
      </section>

      {/* Membership */}
      <section className="section deep membership" id="membership" aria-labelledby="mem-h">
        <Terrain className="terrain t-right" n={13} r0={32} step={34} seed={2.6} sx={1.3} alpha={0.22} />
        <div className="wrap mem-grid">
          <Reveal>
            {h.membership.eyebrow && <p className="eyebrow">{h.membership.eyebrow}</p>}
            <h2 id="mem-h" className="h2">
              {h.membership.heading}
            </h2>
            <p className="lede" style={{ marginTop: 28 }}>
              {h.membership.intro}
            </p>
            <p style={{ marginTop: 32 }}>
              <LinkArrow to={h.membership.link} tone="deep" />
            </p>
          </Reveal>
          <ol className="steps-list">
            {h.membership.steps.map((s, i) => (
              <Reveal as="li" key={s.n} delay={i * 70}>
                <span className="mono">{s.n}</span>
                <b>{s.title}</b>
                <p>{s.line}</p>
              </Reveal>
            ))}
          </ol>
        </div>
      </section>

      {/* Our impact replaces the former competition section, as requested in the website notes. */}
      {h.impact.items.length > 0 && (
        <section className="section alt impact" id="impact" aria-labelledby="impact-h">
          <div className="wrap">
            <Reveal>
              <h2 id="impact-h" className="h2">
                {h.impact.heading}
              </h2>
              {h.impact.intro && (
                <p className="lede impact-intro" style={{ marginTop: 28 }}>
                  {h.impact.intro}
                </p>
              )}
            </Reveal>
            <ul className="impact-grid">
              {h.impact.items.map((item, i) => (
                <Reveal as="li" key={item.title} delay={i * 70}>
                  <b className="impact-figure">{item.figure}</b>
                  <h3>{item.title}</h3>
                  <p>{item.line}</p>
                  {item.source.href && <a className="impact-source" href={item.source.href} target="_blank" rel="noreferrer">{item.source.label}</a>}
                </Reveal>
              ))}
            </ul>
          </div>
        </section>
      )}

      <EventGallery eyebrow={h.gallery.eyebrow} heading={h.gallery.heading} intro={h.gallery.intro} photos={eventPhotos} />

      {/* The caddies */}
      <section className="section alt caddies" aria-labelledby="cad-h">
        <div className="wrap cad-grid">
          <Reveal className="cad-photo">
            <span className="cad-ring" aria-hidden="true" />
            <Photo id={h.caddies.image} shape="circle" sizes="(max-width: 900px) 90vw, 620px" />
          </Reveal>
          <Reveal delay={100}>
            {h.caddies.eyebrow && <p className="eyebrow">{h.caddies.eyebrow}</p>}
            <h2 id="cad-h" className="h2">
              <WithEm text={h.caddies.heading} word={h.caddies.emphasis} />
            </h2>
            <p className="lede" style={{ marginTop: 28 }}>
              {h.caddies.text}
            </p>
            {news[0] && (
              <p style={{ marginTop: 32 }}>
                <LinkArrow to={{ label: news[0].title, href: `/news/${news[0].id}` }} />
              </p>
            )}
          </Reveal>
        </div>
      </section>

      {/* The app */}
      <section className="section deep night app" id="app" aria-labelledby="app-h">
        <span className="app-ring" aria-hidden="true" />
        <div className="wrap app-grid">
          <Reveal className="app-copy">
            {h.app.eyebrow && <p className="eyebrow">{h.app.eyebrow}</p>}
            <h2 id="app-h" className="h2">
              {h.app.heading}
            </h2>
            <p className="lede" style={{ marginTop: 24 }}>
              {h.app.text}
            </p>
            <div className="store-row" style={{ marginTop: 32 }}>
              <StorePill top="Download on the" name="App Store" href={c.brand.appStoreUrl} dark />
              <StorePill top="Get it on" name="Google Play" href={c.brand.playStoreUrl} dark />
            </div>
            <ul className="ticks">
              {h.app.features.map((f) => (
                <li key={f}>{f}</li>
              ))}
            </ul>
          </Reveal>
          <Reveal delay={120} className="phones">
            <figure className="ph p1">
              <PhoneMock id={h.app.iosImage} sizes="(max-width: 700px) 30vw, 240px" />
              <figcaption className="mono">{h.app.captionIos}</figcaption>
            </figure>
            <figure className="ph p2">
              <PhoneMock id={h.app.androidImage} sizes="(max-width: 700px) 30vw, 240px" />
              <figcaption className="mono">{h.app.captionAndroid}</figcaption>
            </figure>
            {posterM && videoM && (
              <figure className="ph p3">
                <VideoPhone poster={posterM.src} posterAlt={posterM.alt} video={videoM.src} caption={h.app.captionVideo} />
                <figcaption className="mono">{h.app.captionVideo}</figcaption>
              </figure>
            )}
          </Reveal>
        </div>
      </section>

      {/* The nineteenth */}
      <section className="section deep finale" aria-labelledby="fin-h">
        <Terrain className="terrain t-right" n={12} r0={34} step={34} seed={2.2} sx={1.3} alpha={0.28} />
        <div className="wrap fin-grid">
          <Reveal>
            {h.finale.eyebrow && <p className="eyebrow">{h.finale.eyebrow}</p>}
            <h2 id="fin-h" className="h1 fin-h">
              {h.finale.headlineA}
              <em className="gold">{h.finale.headlineB}</em>
            </h2>
            <p className="lede" style={{ marginTop: 32 }}>
              {h.finale.text}
            </p>
            <p style={{ marginTop: 36 }}>
              <Btn to={h.finale.button} kind="gold" large />
            </p>
          </Reveal>
          <FinaleCup />
        </div>
      </section>
    </main>
  );
}
