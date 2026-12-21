struct R{value:varint,after:u16}
var r=R{64,0x2233};
export fn clone()->i64{let c=copy(r);return c.value+c.after as i64;}
fn main(){}
