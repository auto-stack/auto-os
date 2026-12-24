use std::collections::BTreeMap;

#[derive(Clone, Debug, PartialEq)]
pub enum J {
    Null,
    Bool(bool),
    Num(f64),
    Str(String),
    Arr(Vec<J>),
    Obj(BTreeMap<String, J>),
}

impl J {
    pub fn get(&self, k: &str) -> Option<&J> {
        match self {
            J::Obj(m) => m.get(k),
            _ => None,
        }
    }
    pub fn s(&self, k: &str) -> &str {
        match self.get(k) {
            Some(J::Str(v)) => v.as_str(),
            _ => "",
        }
    }
    pub fn b(&self, k: &str) -> bool {
        match self.get(k) {
            Some(J::Bool(v)) => *v,
            _ => false,
        }
    }
    pub fn i(&self, k: &str) -> i64 {
        match self.get(k) {
            Some(J::Num(v)) => *v as i64,
            _ => 0,
        }
    }
    pub fn arr(&self, k: &str) -> Vec<J> {
        match self.get(k) {
            Some(J::Arr(v)) => v.clone(),
            _ => Vec::new(),
        }
    }
}

pub fn obj(pairs: Vec<(&str, J)>) -> J {
    let mut m = BTreeMap::new();
    for (k, v) in pairs {
        m.insert(k.to_string(), v);
    }
    J::Obj(m)
}

pub fn js(v: &str) -> J {
    J::Str(v.to_string())
}

pub fn quote(str_in: &str) -> String {
    let mut out = String::with_capacity(str_in.len() + 2);
    out.push('"');
    for c in str_in.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{08}' => out.push_str("\\b"),
            '\u{0c}' => out.push_str("\\f"),
            c if (c as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

pub fn encode(v: &J) -> String {
    match v {
        J::Null => "null".to_string(),
        J::Bool(b) => b.to_string(),
        J::Num(n) => {
            if n.fract() == 0.0 && n.is_finite() {
                format!("{}", *n as i64)
            } else {
                format!("{}", n)
            }
        }
        J::Str(t) => quote(t),
        J::Arr(a) => {
            let parts: Vec<String> = a.iter().map(encode).collect();
            format!("[{}]", parts.join(","))
        }
        J::Obj(m) => {
            let parts: Vec<String> = m.iter().map(|(k, val)| format!("{}:{}", quote(k), encode(val))).collect();
            format!("{{{}}}", parts.join(","))
        }
    }
}

struct P<'a> {
    b: &'a [u8],
    i: usize,
}

impl<'a> P<'a> {
    fn ws(&mut self) {
        while self.i < self.b.len() && matches!(self.b[self.i], b' ' | b'\n' | b'\r' | b'\t') {
            self.i += 1;
        }
    }

    fn hex4(&mut self) -> Result<u32, String> {
        if self.i + 4 > self.b.len() {
            return Err("hex4 eof".into());
        }
        let mut v = 0u32;
        for _ in 0..4 {
            let c = self.b[self.i] as char;
            let d = c.to_digit(16).ok_or("hex4 bad")?;
            v = v * 16 + d;
            self.i += 1;
        }
        Ok(v)
    }

    fn string(&mut self) -> Result<String, String> {
        if self.i >= self.b.len() || self.b[self.i] != b'"' {
            return Err("expected string".into());
        }
        self.i += 1;
        let mut out = String::new();
        let mut seg = self.i;
        while self.i < self.b.len() {
            let c = self.b[self.i];
            if c == b'"' {
                out.push_str(std::str::from_utf8(&self.b[seg..self.i]).map_err(|_| "bad utf8")?);
                self.i += 1;
                return Ok(out);
            }
            if c == b'\\' {
                out.push_str(std::str::from_utf8(&self.b[seg..self.i]).map_err(|_| "bad utf8")?);
                self.i += 1;
                if self.i >= self.b.len() {
                    return Err("escape eof".into());
                }
                let e = self.b[self.i];
                self.i += 1;
                match e {
                    b'"' => out.push('"'),
                    b'\\' => out.push('\\'),
                    b'/' => out.push('/'),
                    b'b' => out.push('\u{08}'),
                    b'f' => out.push('\u{0c}'),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    b'u' => {
                        let h = self.hex4()?;
                        if (0xD800..=0xDBFF).contains(&h) {
                            if self.i + 2 <= self.b.len() && self.b[self.i] == b'\\' && self.b[self.i + 1] == b'u' {
                                self.i += 2;
                                let l = self.hex4()?;
                                if (0xDC00..=0xDFFF).contains(&l) {
                                    let cp = 0x10000 + ((h - 0xD800) << 10) + (l - 0xDC00);
                                    out.push(char::from_u32(cp).ok_or("bad pair")?);
                                } else {
                                    return Err("bad low surrogate".into());
                                }
                            } else {
                                return Err("unpaired high surrogate".into());
                            }
                        } else if (0xDC00..=0xDFFF).contains(&h) {
                            return Err("unpaired low surrogate".into());
                        } else {
                            out.push(char::from_u32(h).ok_or("bad cp")?);
                        }
                    }
                    _ => return Err("bad escape".into()),
                }
                seg = self.i;
            } else {
                self.i += 1;
            }
        }
        Err("unterminated string".into())
    }

    fn value(&mut self, depth: usize) -> Result<J, String> {
        if depth > 128 {
            return Err("depth".into());
        }
        self.ws();
        if self.i >= self.b.len() {
            return Err("value eof".into());
        }
        match self.b[self.i] {
            b'"' => Ok(J::Str(self.string()?)),
            b'{' => {
                self.i += 1;
                let mut m = BTreeMap::new();
                self.ws();
                if self.i < self.b.len() && self.b[self.i] == b'}' {
                    self.i += 1;
                    return Ok(J::Obj(m));
                }
                loop {
                    self.ws();
                    let k = self.string()?;
                    self.ws();
                    if self.i >= self.b.len() || self.b[self.i] != b':' {
                        return Err("expected colon".into());
                    }
                    self.i += 1;
                    let v = self.value(depth + 1)?;
                    m.insert(k, v);
                    self.ws();
                    if self.i >= self.b.len() {
                        return Err("obj eof".into());
                    }
                    if self.b[self.i] == b',' {
                        self.i += 1;
                    } else if self.b[self.i] == b'}' {
                        self.i += 1;
                        return Ok(J::Obj(m));
                    } else {
                        return Err("expected , or }".into());
                    }
                }
            }
            b'[' => {
                self.i += 1;
                let mut a = Vec::new();
                self.ws();
                if self.i < self.b.len() && self.b[self.i] == b']' {
                    self.i += 1;
                    return Ok(J::Arr(a));
                }
                loop {
                    a.push(self.value(depth + 1)?);
                    self.ws();
                    if self.i >= self.b.len() {
                        return Err("arr eof".into());
                    }
                    if self.b[self.i] == b',' {
                        self.i += 1;
                    } else if self.b[self.i] == b']' {
                        self.i += 1;
                        return Ok(J::Arr(a));
                    } else {
                        return Err("expected , or ]".into());
                    }
                }
            }
            b't' if self.b.get(self.i..self.i + 4) == Some(b"true") => {
                self.i += 4;
                Ok(J::Bool(true))
            }
            b'f' if self.b.get(self.i..self.i + 5) == Some(b"false") => {
                self.i += 5;
                Ok(J::Bool(false))
            }
            b'n' if self.b.get(self.i..self.i + 4) == Some(b"null") => {
                self.i += 4;
                Ok(J::Null)
            }
            _ => {
                let start = self.i;
                while self.i < self.b.len() && !matches!(self.b[self.i], b',' | b']' | b'}' | b' ' | b'\n' | b'\r' | b'\t') {
                    self.i += 1;
                }
                let t = std::str::from_utf8(&self.b[start..self.i]).map_err(|_| "num utf8")?;
                t.parse::<f64>().map(J::Num).map_err(|_| format!("bad number {}", t))
            }
        }
    }
}

pub fn parse(input: &str) -> Result<J, String> {
    let mut p = P { b: input.as_bytes(), i: 0 };
    p.ws();
    let v = p.value(0)?;
    p.ws();
    if p.i != p.b.len() {
        return Err("trailing json".into());
    }
    Ok(v)
}
