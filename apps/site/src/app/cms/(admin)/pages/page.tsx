import Link from 'next/link';
import { connection } from 'next/server';
import { getContent } from '@/lib/store';
import { PAGES } from '@/cms/pages';
import { getPageEditorSections, pageSectionLabel } from '@/cms/page-sections';

export default async function PagesIndex() {
  await connection();
  const c = await getContent();
  return (
    <>
      <h1 className="c-h1">Pages</h1>
      <p className="c-lead">Every word, picture and number on these pages is a field. Edit it, save, and the site shows it on the next page load.</p>
      <div className="c-card flush">
        <table className="c-table">
          <thead>
            <tr><th scope="col">Page</th><th scope="col">Path</th><th scope="col">Sections</th><th scope="col"><span className="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            {PAGES.map((p) => {
              const obj = (c as unknown as Record<string, Record<string, unknown>>)[p.key];
              const { keys: sections } = getPageEditorSections(p.key, obj, p.omit);
              return (
                <tr key={p.key}>
                  <td><b>{p.title}</b></td>
                  <td className="c-mono">{p.path}</td>
                  <td>
                    <div className="c-section-links">
                      {sections.map((section) => (
                        <Link
                          key={section}
                          href={`/cms/pages/${p.key}?section=${encodeURIComponent(section)}`}
                          className="c-btn ghost sm"
                        >
                          {pageSectionLabel(section)}
                        </Link>
                      ))}
                    </div>
                  </td>
                  <td className="r">
                    <a href={p.path} target="_blank" rel="noopener noreferrer" className="c-link">View</a>
                    {'  '}
                    <Link href={`/cms/pages/${p.key}`} className="c-btn primary sm">Edit</Link>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="c-muted" style={{ marginTop: 18 }}>
        Live news, scores and membership data are managed in the club admin (<Link href="/cms/managed" className="c-link">see where</Link>). Local-preview news, plans, scoreboard links and booking notices are editable here and never submit to club services. The popups are in <Link href="/cms/brand" className="c-link">Brand and SEO</Link>.
      </p>
    </>
  );
}
