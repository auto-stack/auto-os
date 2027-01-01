// Emit a scalar C library with an explicitly admitted host-side C import.
// The Xtensa ABI is exercised separately by the firmware build and execution.
use ace_foreign_contract::{
    blake3_hex,
    manual::*,
    plan::{ProviderAbi, PROFILE},
    FactsSource, FnFact, FnForm, InterfaceFacts, LaneKind, ResKind, ResOut, ResourceForm,
    ResourceSig, FACTS_FORMAT, RESOURCE_CAP, RESOURCE_SIG_FORMAT,
};
use std::{env, fs, path::PathBuf};

const IMPORTS: [&str; 3] = ["port_load", "port_observe", "port_store"];

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = env::args_os().skip(1).map(PathBuf::from);
    let here = args.next().ok_or("missing source directory")?;
    let out = args.next().ok_or("missing output directory")?;
    let abi = ProviderAbi::current().ok_or("unsupported generator host")?;
    let caps = vec![SOURCE_CAP.into(), RESOURCE_CAP.into()];
    let sig = ResourceSig {
        format: RESOURCE_SIG_FORMAT.into(),
        params: vec![ResKind::I32, ResKind::I32],
        form: ResourceForm::Pure { ret: ResOut::I32 },
        atomic: false,
        noescape: false,
        typed_peer: false,
        wide_scalars: false,
        owned_bytes: false,
        repr_c: false,
        typed_handles: false,
        structured_error: None,
        general_callbacks: false,
        typed_slices: false,
        async_completion: false,
    };
    let table = IMPORTS
        .map(|name| format!("{name}(i32,i32)->i32"))
        .join("\n");
    let manifest = ManualManifest {
        schema: MANUAL_SCHEMA_V2.into(),
        review_id: "os126-port-v2".into(),
        provider: "autoos-port".into(),
        header_digest: blake3_hex(&fs::read(here.join("observe.h"))?),
        physical_table_digest: blake3_hex(table.as_bytes()),
        target: abi.target().into(),
        profile: PROFILE.into(),
        callconv: abi.callconv().into(),
        direction: "source-import".into(),
        facts: InterfaceFacts {
            format: FACTS_FORMAT.into(),
            logical: "autoos/port".into(),
            content_version: "v2".into(),
            source: FactsSource::Typed {
                id: "os126-port-v2".into(),
            },
            functions: IMPORTS
                .into_iter()
                .map(|name| FnFact {
                    symbol: name.into(),
                    completion: None,
                    form: FnForm::Pure {
                        params: vec![LaneKind::I32; 2],
                        ret: LaneKind::I32,
                    },
                    error_model: None,
                    semantic_ref: None,
                    resource: Some(sig.clone()),
                })
                .collect(),
            // In this ABI Pure denotes a total return without a status/out pair.
            effects: vec!["checked".into()],
            capabilities: caps.clone(),
        },
        declarations: IMPORTS
            .into_iter()
            .map(|name| ManualDecl {
                source_name: name.into(),
                symbol: name.into(),
                context_symbol: None,
            })
            .collect(),
    };
    let authority = HostAuthority {
        review_id: manifest.review_id.clone(),
        contract_digest: manifest.contract_digest()?,
        provider: manifest.provider.clone(),
        provider_digest: blake3_hex(&fs::read(here.join("../observe.c"))?),
        header_digest: manifest.header_digest.clone(),
        physical_table_digest: manifest.physical_table_digest.clone(),
        target: manifest.target.clone(),
        capabilities: caps.iter().cloned().collect(),
        available_symbols: IMPORTS.into_iter().map(String::from).collect(),
        binding_generation: 1,
    };
    let foreign = manifest.admit(&authority)?;
    let mut source = fs::read_to_string(here.join("choose.at"))?;
    source.push('\n');
    source.push_str(&fs::read_to_string(here.join("../../../core/kernel.at"))?);
    fs::write(out.join("combined.at"), &source)?;
    let mut query = ace_source_query::SourceQuerySession::new("esp32", "combined");
    query.set_foreign(Some(foreign.clone()));
    let product = ace_source_query::compile_text_record_product(
        &source,
        "combined.at",
        &caps,
        "esp32",
        "combined",
        &mut query,
    )
    .map_err(|diagnostics| format!("combined.at: {diagnostics:?}"))?;
    let view = ace_a2x_core::SemanticView::from_checked(&product.compiled.checked)
        .map_err(|e| format!("HIR: {e:?}"))?;
    let fileset =
        ace_a2x_c::foreign::assemble_library(&view, &foreign, &product.compiled.input_hash)
            .map_err(|e| format!("a2c: {e:?}"))?;
    for (name, content) in fileset.files {
        match name.as_str() {
            "generated.c" | "a2x_c_runtime.h" | "foreign_imports.h" | "foreign_runtime.c" => {
                fs::write(out.join(name), content)?
            }
            _ => return Err(format!("unexpected a2c output: {name}").into()),
        }
    }
    fs::write(out.join("manifest.json"), fileset.manifest)?;
    println!(
        "a2c host={} provider={} generated={}",
        abi.target(),
        authority.provider_digest,
        out.display()
    );
    Ok(())
}
