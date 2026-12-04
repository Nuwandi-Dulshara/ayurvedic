import { useId, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Button, Feedback, format } from '../common/UI';
export const field = (name, label, type = 'text', options = {}) => ({ name, label, type, ...options });
export function Field({ definition: d, form }) {
  const uid = useId();
  const [visible, setVisible] = useState(false);
  const { error } = form.getFieldState(d.name, form.formState);
  const type = visible && d.type === 'password' ? 'text' : d.type;
  const bind = form.register(d.name, {
    required: d.required && (d.type !== 'file' ? 'This field is required.' : false),
    validate: {
      file: value => {
        if (d.type !== 'file') return true;
        if (d.required && !value?.length) return 'Select a file.';
        return d.validate?.(value, form.getValues()) ?? true;
      },
      input: value => {
        if (d.type === 'file') return true;
        if (value && d.type === 'email' && !/^\S+@\S+\.\S+$/.test(value)) return 'Enter a valid email address.';
        if (typeof value === 'string' && d.required && !value.trim()) return 'This field is required.';
        return d.validate?.(value, form.getValues()) ?? true;
      },
    },
    minLength: d.minLength ? { value: d.minLength, message: 'Use at least ' + d.minLength + ' characters.' } : undefined,
    min: d.min != null ? { value: d.min, message: 'Minimum value is ' + d.min + '.' } : undefined,
    max: d.max != null ? { value: d.max, message: 'Maximum value is ' + d.max + '.' } : undefined,
  });
  const props = { id: uid, 'aria-invalid': Boolean(error), 'aria-describedby': error ? uid + '-error' : d.help ? uid + '-help' : undefined, 'aria-required': Boolean(d.required), ...bind };
  const control = d.type === 'select' ? <select {...props}><option value="">Select an option</option>{d.options.map(item => <option key={item.value ?? item} value={item.value ?? item}>{item.label ?? item}</option>)}</select> :
    d.type === 'textarea' ? <textarea rows={4} {...props} /> :
    d.type === 'radio' ? <div className="stack">{d.options.map((item, index) => <label key={item.value ?? item}><input {...bind} aria-describedby={props['aria-describedby']} aria-invalid={Boolean(error)} id={uid + '-' + index} type="radio" value={item.value ?? item} /> {item.label ?? item}</label>)}</div> :
    <input type={type} autoComplete={d.autoComplete} accept={d.accept} multiple={d.multiple} min={d.min} max={d.max} list={d.suggestions?.length ? uid + '-list' : undefined} {...props} />;
  return <div className={'field ' + (d.type === 'checkbox' ? 'check' : '')}>
    {d.type === 'radio' ? <fieldset><legend>{d.label}{d.required && ' *'}</legend>{control}</fieldset> : <><label htmlFor={uid}>{d.label}{d.required && ' *'}</label>{control}</>}
    {d.suggestions?.length > 0 && <datalist id={uid + '-list'}>{d.suggestions.map(value => <option key={value} value={value} />)}</datalist>}
    {d.type === 'password' && <button className="text-button" type="button" onClick={() => setVisible(value => !value)} aria-pressed={visible}>{visible ? 'Hide password' : 'Show password'}</button>}
    {d.help && <small id={uid + '-help'}>{d.help}</small>}
    {error && <small className="validation" id={uid + '-error'} role="alert">{error.message}</small>}
  </div>;
}
export const Fields = ({ fields, form }) => <div className="form-grid">{fields.map(d => <Field key={d.name} definition={d} form={form} />)}</div>;
export function ActionForm({ fields, submit, label = 'Save changes', initial, children, onSuccess }) {
  const form = useForm({ defaultValues: initial });
  const [state, setState] = useState({});
  return <form noValidate className="stack" onSubmit={form.handleSubmit(async values => {
    setState({});
    try {
      const payload = Object.fromEntries(fields.filter(field => field.name in values).map(field => [field.name, values[field.name]]));
      const result = await submit(payload);
      setState({ done: true });
      onSuccess?.(result);
    }
    catch (error) { setState({ error }); }
  })}>
    <Fields fields={fields} form={form} />
    {children}
    {state.error && <Feedback kind="error" title="Request unsuccessful">{state.error.message}</Feedback>}
    {state.done && <Feedback kind="success" title="Request confirmed">The service accepted your submission.</Feedback>}
    <div><Button type="submit" disabled={form.formState.isSubmitting}>{form.formState.isSubmitting ? 'Submitting…' : label}</Button></div>
  </form>;
}
export function Review({ fields, values }) {
  return <dl className="details">{fields.filter(d => d.type !== 'password').map(d => {
    const value = values[d.name];
    return <div key={d.name}><dt>{d.label}</dt><dd>{d.type === 'file' ? Array.from(value || []).map(file => file.name).join(', ') || '—' : format(value)}</dd></div>;
  })}</dl>;
}
export function Wizard({ steps, label, pendingLabel = 'Submitting…', submit, children, dynamicFields, extraReview }) {
  const form = useForm({ shouldUnregister: false });
  const [step, setStep] = useState(0);
  const [error, setError] = useState();
  const review = step === steps.length;
  const current = steps[step];
  async function next(event) {
    event.preventDefault();
    setError(undefined);
    const additional = dynamicFields?.(step, form) || [];
    if (additional.includes('qualifications') && !form.getValues('qualifications')?.length) {
      setError(new Error('Add at least one educational qualification.'));
      return;
    }
    if (await form.trigger([...current.fields.map(d => d.name), ...additional], { shouldFocus: true })) setStep(step + 1);
  }
  return <form className="stack" noValidate onSubmit={review ? form.handleSubmit(async values => {
    try { setError(undefined); await submit(values); } catch (problem) { setError(problem); }
  }) : event => event.preventDefault()}>
    <ol className="progress" aria-label="Form progress">{[...steps.map(s => s.title), 'Review'].map((title, index) => <li key={title} aria-current={index === step ? 'step' : undefined}>{index + 1}. {title}</li>)}</ol>
    <h2>{review ? 'Review your information' : current.title}</h2>
    {review ? <Review fields={steps.flatMap(s => s.fields)} values={form.getValues()} /> : <Fields fields={current.fields} form={form} />}
    {review && extraReview?.(form.getValues())}
    {children?.(step, form)}
    {error && <Feedback kind="error" title="Submission unavailable">{error.message}</Feedback>}
    <div className="actions">{step > 0 && <Button variant="outline" onClick={() => { setError(undefined); setStep(step - 1); }}>Previous</Button>}
      {review ? <Button key="submit" type="submit" disabled={form.formState.isSubmitting}>{form.formState.isSubmitting ? pendingLabel : label}</Button> :
        <Button key="advance" onClick={next}>{step + 1 === steps.length ? 'Review' : 'Next'}</Button>}</div>
    {form.formState.isSubmitting && <progress aria-label={pendingLabel} />}
  </form>;
}
