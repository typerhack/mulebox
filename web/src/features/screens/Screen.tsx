// One screen where a page has nothing to show (M36.7): the courier, the name with a code when there is
// one to look up (an HTTP status or an error code of docs/errors.md), what happened, what to do. It stands
// under the header in the app, and is the whole page where there is none (`whole`) or where the server
// makes it (served.tsx). Its look is styles/screen.css alone, as those pages have no other stylesheet.

import type { ReactNode } from "react";

import { logoOf } from "../../lib/logos";
import { WithCode } from "../../ui/Code";
import { Courier, type Scene } from "./Courier";

const MULE = logoOf("e").mark;

export interface ScreenProps {
  scene: Scene;
  code?: string | number;
  title: string;
  say: string[];         // a line each; `backticks` mark a command
  whole?: boolean;
  children?: ReactNode;  // the command that helps, a way back
}

export function Screen({ scene, code, title, say, whole, children }: ScreenProps) {
  return (
    <main className={whole ? "screen screen-whole" : "screen"}>
      <Courier scene={scene} />
      <p className="screen-name">
        <svg aria-hidden="true" viewBox="0 0 32 32" dangerouslySetInnerHTML={{ __html: MULE }} />mulebox{code !== undefined && <code>{code}</code>}
      </p>
      <h1>{title}</h1>
      <div className="screen-say" role="status">
        {say.map((line) => <p key={line}><WithCode text={line} codeClassName="screen-code" /></p>)}
      </div>
      {children && <div className="screen-way">{children}</div>}
    </main>
  );
}
