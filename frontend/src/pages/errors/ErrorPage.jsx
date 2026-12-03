import { Button, PageHeader } from '../../components/common/UI';
const content = {
 '403':['Access denied','Your account does not have access to this page.'],
 '404':['Page not found','Check the address or return to the home page.'],
 '503':['Service unavailable','The application could not load this page. Please try again later.'],
};
export function ErrorPage({code}) {
 const [title,summary] = content[code];
 return <section className="wrap section prose"><p className="eyebrow">{code}</p><PageHeader title={title}>{summary}</PageHeader><Button to="/">Go to homepage</Button></section>;
}