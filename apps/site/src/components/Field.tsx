'use client';
import { useId } from 'react';

type Common = { label: string; error?: string; help?: string; className?: string };

type Change = React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>;
export function TextField({ label, error, help, className = '', as = 'input', ...rest }: Common & { as?: 'input' | 'textarea'; onChange?: (e: Change) => void } & Omit<React.InputHTMLAttributes<HTMLInputElement>, 'onChange'>) {
  const id = useId();
  const describedBy = [error ? `${id}-e` : '', help ? `${id}-h` : ''].filter(Boolean).join(' ') || undefined;
  const props = { id, 'aria-invalid': !!error, 'aria-describedby': describedBy, ...rest };
  return (
    <div className={`field ${error ? 'has-error' : ''} ${className}`}>
      <label htmlFor={id}>{label}</label>
      {as === 'textarea' ? <textarea {...(props as React.TextareaHTMLAttributes<HTMLTextAreaElement>)} /> : <input {...(props as React.InputHTMLAttributes<HTMLInputElement>)} />}
      {help && !error && (
        <p id={`${id}-h`} className="field-help">
          {help}
        </p>
      )}
      {error && (
        <p id={`${id}-e`} className="field-err" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function CheckField({ checked, onChange, error, children }: { checked: boolean; onChange: (v: boolean) => void; error?: string; children: React.ReactNode }) {
  const id = useId();
  return (
    <div>
      <label className={`checkrow ${error ? 'has-error' : ''}`} htmlFor={id}>
        <input id={id} type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} aria-invalid={!!error} aria-describedby={error ? `${id}-e` : undefined} />
        <span className="box" aria-hidden="true">
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
            <path d="m2 8.6 3.6 3.6L14 3.6" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
        <span>{children}</span>
      </label>
      {error && (
        <p id={`${id}-e`} className="field-err" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
