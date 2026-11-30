// ETHER deliberately does not expose shell execution or skill scripts.
// This fail-closed module satisfies the Agents SDK's optional peer import
// without bundling a shell implementation into the Worker.
export class Bash {
  constructor() {
    throw new Error("Shell execution is disabled in ETHER.");
  }
}

export function defineCommand(): never {
  throw new Error("Shell execution is disabled in ETHER.");
}
