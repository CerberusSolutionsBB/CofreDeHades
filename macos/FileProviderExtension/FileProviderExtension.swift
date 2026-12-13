// ESQUELETO NÃO TESTADO — ver macos/README.md.
//
// Ponto de partida para a extensão File Provider do Cofre de Hades.
// Não compila como está fora de um projeto Xcode com o target
// "File Provider Extension", e a ponte com o motor Python (sessão,
// senha do cofre, cache) ainda não existe. O caminho funcional no
// Mac hoje é a pasta montada via macFUSE (`hades mount`).

import FileProvider
import Foundation

final class FileProviderExtension: NSObject, NSFileProviderReplicatedExtension {
    let domain: NSFileProviderDomain

    required init(domain: NSFileProviderDomain) {
        self.domain = domain
        super.init()
    }

    func invalidate() {
        // Encerrar conexões com o serviço local do Cofre de Hades.
    }

    func item(
        for identifier: NSFileProviderItemIdentifier,
        request: NSFileProviderRequest,
        completionHandler: @escaping (NSFileProviderItem?, Error?) -> Void
    ) -> Progress {
        // TODO: pedir o item (nome, tamanho, estado) ao serviço local.
        completionHandler(nil, NSFileProviderError(.noSuchItem))
        return Progress()
    }

    func fetchContents(
        for itemIdentifier: NSFileProviderItemIdentifier,
        version requestedVersion: NSFileProviderItemVersion?,
        request: NSFileProviderRequest,
        completionHandler: @escaping (URL?, NSFileProviderItem?, Error?) -> Void
    ) -> Progress {
        // TODO: baixar sob demanda via serviço local (cache de 10 GB)
        // e entregar a URL do arquivo materializado.
        completionHandler(nil, nil, NSFileProviderError(.noSuchItem))
        return Progress()
    }

    func enumerator(
        for containerItemIdentifier: NSFileProviderItemIdentifier,
        request: NSFileProviderRequest
    ) throws -> NSFileProviderEnumerator {
        // TODO: enumerador que lista a pasta a partir do índice do cofre.
        throw NSFileProviderError(.noSuchItem)
    }
}
