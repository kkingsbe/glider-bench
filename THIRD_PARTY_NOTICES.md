# Third-party notices

## Model prices

`src/gliderbench/data/model_prices.json` contains a converted subset of the
[LiteLLM price table](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json).
The snapshot records its date and source. The conversion in
`tools/update_model_prices.py` selects priced models and converts rates to USD
per million tokens. The following [license](https://github.com/BerriAI/litellm/blob/main/LICENSE)
applies to that material.

MIT License

Copyright (c) 2023 Berri AI

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Mission Control

The production build writes dependency notices to `static/licenses.md` in
`gliderbench.mission_control`. The running server serves that file at
`/static/licenses.md`. Keep it with the built interface when redistributing it.
Python and Node dependencies are listed in `uv.lock` and
`frontend/package-lock.json` and retain their respective licenses.
